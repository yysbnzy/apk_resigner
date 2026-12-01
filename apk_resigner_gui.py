#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
APK 签名替换工具 - 便携版 GUI
支持从 _tools/ 目录加载内置依赖，无需系统安装
"""

import os
import re
import sys
import subprocess
import shutil
import threading
import hashlib
import zipfile
import urllib.request
from pathlib import Path
from datetime import datetime

# Windows GUI 程序执行 adb/apksigner/keytool 时禁止创建控制台窗口。
# 统一包装 subprocess，所有后续导入的功能模块共同生效，命令参数和返回结果不变。
if sys.platform == 'win32':
    _original_subprocess_run = subprocess.run
    _original_subprocess_popen = subprocess.Popen

    def _hide_console_kwargs(kwargs):
        options = dict(kwargs)
        options['creationflags'] = options.get('creationflags', 0) | subprocess.CREATE_NO_WINDOW
        if options.get('startupinfo') is None:
            startupinfo = subprocess.STARTUPINFO()
            startupinfo.dwFlags |= subprocess.STARTF_USESHOWWINDOW
            startupinfo.wShowWindow = 0  # SW_HIDE
            options['startupinfo'] = startupinfo
        return options

    def _run_without_console(*args, **kwargs):
        return _original_subprocess_run(*args, **_hide_console_kwargs(kwargs))

    class _PopenWithoutConsole(_original_subprocess_popen):
        def __init__(self, *args, **kwargs):
            super().__init__(*args, **_hide_console_kwargs(kwargs))

    subprocess.run = _run_without_console
    subprocess.Popen = _PopenWithoutConsole

try:
    import tkinter as tk
    from tkinter import ttk, filedialog, messagebox, scrolledtext
except ImportError:
    import Tkinter as tk
    from Tkinter import ttk, filedialog, messagebox, scrolledtext

# 显式加载 cryptography 的 Windows 原生依赖，避免 _rust.pyd 找不到稳定 ABI
NATIVE_PRELOAD_ERRORS = []
if sys.platform == 'win32' and getattr(sys, 'frozen', False):
    import ctypes
    native_dir = Path(getattr(sys, '_MEIPASS', Path(sys.executable).parent))
    for dll_name in ('python3.dll', 'VCRUNTIME140.dll', 'VCRUNTIME140_1.dll'):
        try:
            ctypes.WinDLL(str(native_dir / dll_name))
        except OSError as exc:
            NATIVE_PRELOAD_ERRORS.append(f"{dll_name}: {exc}")

# 新增 ADB 模块导入
try:
    from adb_manager import ADBManager, DeviceInfo, PackageInfo, ExportResult, ADBError
    from backup_manager import BackupManager, BackupInfo, BackupResult
    from install_manager import InstallManager, InstallResult, InstallLog
    ADB_AVAILABLE = True
except ImportError:
    ADB_AVAILABLE = False

# 新增证书扫描器导入
try:
    from cert_scanner import CertScanner, RootCertScanner, APKCertInfo, DeviceAppCertInfo, CRYPTO_AVAILABLE as CERT_CRYPTO_AVAILABLE, CRYPTO_IMPORT_ERROR as CERT_CRYPTO_IMPORT_ERROR
    CERT_SCANNER_AVAILABLE = True
except ImportError as exc:
    CERT_SCANNER_AVAILABLE = False
    CERT_CRYPTO_AVAILABLE = False
    CERT_CRYPTO_IMPORT_ERROR = str(exc)


def _cert_crypto_error_message():
    details = NATIVE_PRELOAD_ERRORS.copy()
    if CERT_CRYPTO_IMPORT_ERROR:
        details.append(CERT_CRYPTO_IMPORT_ERROR)
    message = "证书扫描器初始化失败。\n\ncryptography 已内置，无需重复安装。"
    if details:
        message += "\n\n详细错误：\n" + "\n".join(details)
    return message

# Lazy import pure_python_sign to avoid cryptography dependency at startup
try:
    from pure_python_sign import PurePythonAPKSigner, CRYPTO_AVAILABLE
except ImportError:
    PurePythonAPKSigner = None
    CRYPTO_AVAILABLE = False

# 安全启动验签故障注入模块（仅使用 Python 标准库）
from secure_boot_tamper import SecureBootTamperFrame
# UDS 27 Seed&Key 换算及 DLL 生成模块
from seedkey_tool import SeedKeyFrame
from debug_symbol_tool import DebugSymbolFrame
# 串口调试工具（首个页签）
from serial_tool import SerialToolFrame


class ToolManager:
    """管理工具路径，优先使用内置工具"""

    def __init__(self):
        if getattr(sys, 'frozen', False):
            if hasattr(sys, '_MEIPASS'):
                self.base_dir = Path(sys._MEIPASS)
            else:
                self.base_dir = Path(sys.executable).parent
        else:
            self.base_dir = Path(__file__).parent

        # 源码运行时兼容：优先脚本同目录，支持在上级目录查找 _tools
        self.tools_dir = self._find_tools_dir()
        self.java_dir = self.tools_dir / "java" / "bin"
        self.tool_paths = {}
        # 在GUI日志就绪前用print输出，便于源码运行时排查
        print(f"[ToolManager] 工具目录: {self.tools_dir}")
        if not self.tools_dir.exists():
            print("[ToolManager] 警告: _tools 目录不存在，将回退到系统工具")
        self._detect_tools()

    def _find_tools_dir(self):
        """查找 _tools 目录，优先内置，回退到系统环境"""
        candidates = [self.base_dir]
        # 向上最多搜索 3 层父目录，方便复制/移动项目后仍能定位
        parent = self.base_dir
        for _ in range(3):
            parent = parent.parent
            candidates.append(parent)
        # 额外尝试脚本入口所在目录
        if sys.argv and sys.argv[0]:
            candidates.append(Path(sys.argv[0]).parent)

        seen = set()
        for d in candidates:
            d = d.resolve()
            if d in seen:
                continue
            seen.add(d)
            tools_dir = d / "_tools"
            if tools_dir.exists() and tools_dir.is_dir():
                # 至少包含 java/bin 或 apktool.jar 才认为是有效工具目录
                if (tools_dir / "java" / "bin" / "java.exe").exists() or \
                   (tools_dir / "java" / "bin" / "java").exists() or \
                   (tools_dir / "apktool.jar").exists() or \
                   (tools_dir / "keytool.exe").exists() or \
                   (tools_dir / "keytool").exists():
                    return tools_dir
        # 默认返回脚本同目录下的 _tools，即使不存在，后续会回退系统工具
        return self.base_dir / "_tools"

    def _detect_tools(self):
        apktool_jar = self.tools_dir / "apktool.jar"
        if apktool_jar.exists():
            self.tool_paths['apktool'] = str(apktool_jar)
        elif shutil.which('apktool'):
            self.tool_paths['apktool'] = 'apktool'

        zipalign = self._find_tool("zipalign", [".exe", ""])
        if zipalign:
            self.tool_paths['zipalign'] = zipalign

        apksigner = self._find_tool("apksigner", [".bat", ".exe", ""])
        if apksigner:
            self.tool_paths['apksigner'] = apksigner

        java = self._find_java()
        if java:
            self.tool_paths['java'] = java
            keytool = self._find_jdk_tool("keytool", [".exe", ""])
            if keytool:
                self.tool_paths['keytool'] = keytool
            elif shutil.which('keytool'):
                self.tool_paths['keytool'] = 'keytool'

            jarsigner = self._find_jdk_tool("jarsigner", [".exe", ""])
            if jarsigner:
                self.tool_paths['jarsigner'] = jarsigner
            elif shutil.which('jarsigner'):
                self.tool_paths['jarsigner'] = 'jarsigner'

        adb = self._find_tool("adb", [".exe", ""])
        if adb:
            self.tool_paths['adb'] = adb
        elif shutil.which('adb'):
            self.tool_paths['adb'] = 'adb'

    def _find_java(self):
        """查找可用的 Java，优先检查内置的，验证 java.dll 是否配套"""
        # 检查内置 java（java.exe + java.dll 必须在同一目录）
        java_exe = self.java_dir / "java.exe"
        if java_exe.exists() and (java_exe.parent / "java.dll").exists():
            return str(java_exe)
        java_exe = self.tools_dir / "java.exe"
        if java_exe.exists() and (java_exe.parent / "java.dll").exists():
            return str(java_exe)
        # 回退到系统 Java
        sys_java = shutil.which('java')
        if sys_java:
            return sys_java
        return None

    def _find_tool(self, name, exts, subdir=None):
        """查找工具，优先内置，但需确认配套 java 可用"""
        search_dirs = [self.tools_dir]
        if subdir:
            search_dirs.append(self.tools_dir / subdir)
        for d in search_dirs:
            for ext in exts:
                path = d / f"{name}{ext}"
                if path.exists():
                    return str(path)
        sys_path = shutil.which(name)
        if sys_path:
            return sys_path
        return None

    def _find_jdk_tool(self, name, exts):
        """查找 JDK 工具（keytool/jarsigner），优先与 java 同目录"""
        java_path = self.tool_paths.get('java')
        if java_path:
            java_dir = Path(java_path).parent
            for ext in exts:
                path = java_dir / f"{name}{ext}"
                if path.exists():
                    return str(path)
        # 回退到系统搜索
        sys_path = shutil.which(name)
        if sys_path:
            return sys_path
        return None

    def get_cmd(self, tool_name):
        """获取工具命令列表（处理 .jar 需要 java -jar）"""
        path = self.tool_paths.get(tool_name)
        if not path:
            return None
        if tool_name == 'apktool' and path.endswith('.jar'):
            java = self.tool_paths.get('java')
            if java:
                return [java, '-jar', path]
            return None
        return [path]

    def check_all(self):
        required = ['apktool', 'zipalign', 'apksigner', 'keytool']
        missing = []
        for tool in required:
            if not self.tool_paths.get(tool):
                missing.append(tool)
        return missing

    def get_info(self):
        lines = ["工具检测状态:"]
        for tool, path in sorted(self.tool_paths.items()):
            source = "内置" if self.tools_dir in Path(path).parents or self.tools_dir == Path(path).parent else "系统"
            lines.append(f"  OK {tool}: {source} ({Path(path).name})")
        missing = self.check_all()
        if missing:
            lines.append(f"\n  X 缺失: {', '.join(missing)}")
        return '\n'.join(lines)


class APKResignerGUI:
    def __init__(self, root):
        self.root = root
        self.root.title("APK 签名替换工具 v2.3.18")
        self.root.geometry("1300x800")
        self.root.minsize(800, 700)

        self.work_dir = Path(os.path.expanduser("~")) / "apk_resign_work"
        self.work_dir.mkdir(exist_ok=True)

        self.apk_path = tk.StringVar()
        self.keystore_path = tk.StringVar()
        self.alias = tk.StringVar(value="testkey")
        self.password = tk.StringVar(value="123456")
        self.auto_generate_key = tk.BooleanVar(value=True)
        self.detected_scheme = tk.StringVar(value="v2+v3+v4")
        self.has_v1 = False
        self.has_v2 = False
        self.has_v3 = False
        self.has_v4 = False

        self.tools = ToolManager()
        if CRYPTO_AVAILABLE:
            self.pure_python = PurePythonAPKSigner(str(self.work_dir))
        else:
            self.pure_python = None
        self.pure_python_mode = False

        # ────────────────────────────────────────
        # 新增 ADB 相关初始化
        # ────────────────────────────────────────
        self.adb_manager = None
        self.backup_manager = None
        self.install_manager = None
        self.selected_device = None
        self.selected_package = tk.StringVar()
        self.scanned_packages = []  # 扫描到的应用列表
        self._error_dialog_open = False
        self._init_adb_modules()

        self.build_ui()
        self.log(self.tools.get_info(), "INFO")

        missing = self.tools.check_all()
        if missing:
            self.log(f"\n警告: 缺少必需工具: {', '.join(missing)}", "WARNING")
            self.log("纯 Python 模式已启用：V1-only 签名可用，无需 JDK/Android SDK", "INFO")
            self.pure_python_mode = True
            self.status_var.set(f"纯 Python 模式 (缺少: {', '.join(missing)})")
        else:
            self.status_var.set("就绪 (全部内置)")

    def _init_adb_modules(self):
        """初始化 ADB 相关模块"""
        if not ADB_AVAILABLE:
            print("ADB 模块未加载（adb_manager.py 不存在）")
            return
        
        try:
            self.adb_manager = ADBManager(self.tools, logger=self._adb_cmd_log)
            self.backup_manager = BackupManager()
            self.install_manager = InstallManager(self.adb_manager, logger=self._adb_cmd_log)
            print("ADB 模块初始化完成")
        except Exception as e:
            print(f"ADB 模块初始化失败: {e}")

    def build_ui(self):
        """构建UI - 串口调试工具 / APK签名工具 / 证书扫描 / 安全启动文件篡改 / 27密钥换算 / 调试符"""
        self.root.columnconfigure(0, weight=1)
        self.root.rowconfigure(0, weight=1)
        
        # 创建顶级Notebook
        self.top_notebook = ttk.Notebook(self.root)
        self.top_notebook.grid(row=0, column=0, sticky=(tk.W, tk.E, tk.N, tk.S))

        # ========== 第一页: 串口调试工具 ==========
        serial_tool_tab = SerialToolFrame(self.top_notebook)
        self.top_notebook.add(serial_tool_tab, text="串口调试工具")
        self.serial_tool_tab = serial_tool_tab
        
        # ========== 第二页: APK签名工具 ==========
        apk_tool_tab = ttk.Frame(self.top_notebook, padding="10")
        self.top_notebook.add(apk_tool_tab, text="APK签名工具")
        self._build_apk_tool_tab(apk_tool_tab)
        
        # ========== 第三页: 证书扫描 ==========
        cert_scanner_tab = ttk.Frame(self.top_notebook, padding="10")
        self.top_notebook.add(cert_scanner_tab, text="证书扫描")
        self._build_cert_scanner_tab(cert_scanner_tab)

        # ========== 第四页: 安全启动文件篡改 ==========
        secure_boot_tab = SecureBootTamperFrame(self.top_notebook)
        self.top_notebook.add(secure_boot_tab, text="安全启动文件篡改")
        self.secure_boot_tab = secure_boot_tab

        # ========== 第五页: 27密钥换算 ==========
        seedkey_tab = SeedKeyFrame(self.top_notebook)
        self.top_notebook.add(seedkey_tab, text="27密钥换算")
        self.seedkey_tab = seedkey_tab

        # ========== 第六页: 调试符 ==========
        debug_symbol_tab = DebugSymbolFrame(self.top_notebook, self)
        self.top_notebook.add(debug_symbol_tab, text="调试符")
        self.debug_symbol_tab = debug_symbol_tab

        # 绑定顶级页签切换事件
        self.top_notebook.bind("<<NotebookTabChanged>>", self._on_top_notebook_changed)

    def _build_apk_tool_tab(self, parent):
        """构建APK签名工具页（原有功能）"""
        main_frame = ttk.Frame(parent, padding="10")
        main_frame.grid(row=0, column=0, sticky=(tk.W, tk.E, tk.N, tk.S))
        parent.columnconfigure(0, weight=1)
        parent.rowconfigure(0, weight=1)
        main_frame.columnconfigure(1, weight=1)
        main_frame.rowconfigure(6, weight=1)

        title_label = ttk.Label(main_frame, text="APK 签名替换工具 v2.3.18", font=("Microsoft YaHei", 16, "bold"))
        title_label.grid(row=0, column=0, columnspan=2, pady=(0, 5), sticky=tk.W)

        self.btn_help = ttk.Button(main_frame, text="使用说明", command=self.show_help, width=12)
        self.btn_help.grid(row=0, column=2, pady=(0, 5), sticky=tk.E)

        file_frame = ttk.LabelFrame(main_frame, text="文件选择", padding="10")
        file_frame.grid(row=1, column=0, columnspan=3, sticky=(tk.W, tk.E), pady=5)
        file_frame.columnconfigure(1, weight=1)

        ttk.Label(file_frame, text="APK 文件:").grid(row=0, column=0, sticky=tk.W, padx=5)
        ttk.Entry(file_frame, textvariable=self.apk_path).grid(row=0, column=1, sticky=(tk.W, tk.E), padx=5)
        ttk.Button(file_frame, text="浏览...", command=self.browse_apk).grid(row=0, column=2, padx=5)

        ttk.Label(file_frame, text="密钥库:").grid(row=1, column=0, sticky=tk.W, padx=5, pady=5)
        ttk.Entry(file_frame, textvariable=self.keystore_path, state="readonly").grid(row=1, column=1, sticky=(tk.W, tk.E), padx=5)
        ttk.Button(file_frame, text="浏览...", command=self.browse_keystore).grid(row=1, column=2, padx=5)

        ttk.Checkbutton(file_frame, text="自动生成测试密钥", variable=self.auto_generate_key, command=self.toggle_keystore).grid(row=2, column=0, columnspan=3, sticky=tk.W, padx=5)

        self.scheme_label = ttk.Label(file_frame, text="检测到签名: 未选择APK", foreground="gray")
        self.scheme_label.grid(row=3, column=0, columnspan=3, sticky=tk.W, padx=5, pady=5)

        self.progress = ttk.Progressbar(main_frame, mode="indeterminate")
        self.progress.grid(row=4, column=0, columnspan=3, sticky=(tk.W, tk.E), pady=2)

        # 状态栏
        self.status_var = tk.StringVar(value="就绪")
        status_bar = ttk.Label(main_frame, textvariable=self.status_var, relief=tk.SUNKEN)
        status_bar.grid(row=5, column=0, columnspan=3, sticky=(tk.W, tk.E), pady=5)

        # ADB Notebook 标签页
        if ADB_AVAILABLE:
            self._build_adb_notebook(main_frame, 6)
        else:
            ttk.Label(main_frame, text="ADB模块未加载", foreground="gray").grid(row=6, column=0, columnspan=3, pady=10)

    def _build_cert_scanner_tab(self, parent):
        """构建证书扫描页（含两个子页签）"""
        parent.columnconfigure(0, weight=1)
        parent.rowconfigure(0, weight=1)
        
        # 子Notebook
        cert_notebook = ttk.Notebook(parent)
        cert_notebook.grid(row=0, column=0, sticky=(tk.W, tk.E, tk.N, tk.S))
        
        # 子页签1: APK证书扫描
        apk_cert_tab = ttk.Frame(cert_notebook, padding="10")
        cert_notebook.add(apk_cert_tab, text="APK证书扫描")
        self._build_apk_cert_scanner_ui(apk_cert_tab)
        
        # 子页签2: 车机证书扫描
        device_cert_tab = ttk.Frame(cert_notebook, padding="10")
        cert_notebook.add(device_cert_tab, text="车机证书扫描")
        self._build_device_cert_scanner_ui(device_cert_tab)

    def _build_adb_notebook(self, main_frame, row=8):
        """构建 ADB 相关 Notebook 标签页"""
        # Notebook 容器
        notebook = ttk.Notebook(main_frame)
        notebook.grid(row=row, column=0, columnspan=3, sticky=(tk.W, tk.E, tk.N, tk.S), pady=10)
        main_frame.rowconfigure(row, weight=1)

        # Tab 5: 本地签名（移到最前面）
        config_tab = ttk.Frame(notebook, padding="10")
        notebook.add(config_tab, text="本地APK签名")
        self._build_config_tab(config_tab)

        # Tab 1: 设备连接
        device_tab = ttk.Frame(notebook, padding="10")
        notebook.add(device_tab, text="ADB设备")
        self._build_device_tab(device_tab)

        # Tab 2: 应用列表
        app_tab = ttk.Frame(notebook, padding="10")
        notebook.add(app_tab, text="应用列表")
        self._build_app_tab(app_tab)

        # Tab 3: 备份还原
        backup_tab = ttk.Frame(notebook, padding="10")
        notebook.add(backup_tab, text="备份还原")
        self._build_backup_tab(backup_tab)

        # Tab 4: 操作日志（扩展现有日志）
        log_tab = ttk.Frame(notebook, padding="10")
        notebook.add(log_tab, text="ADB日志")
        self._build_adb_log_tab(log_tab)
        
        # 保存 notebook 引用并绑定页签切换事件
        self._notebook = notebook
        notebook.bind("<<NotebookTabChanged>>", self._on_notebook_tab_changed)

    def _build_config_tab(self, parent):
        """构建本地APK签名标签页（使用主界面已选的APK文件）"""
        parent.columnconfigure(0, weight=1)
        parent.rowconfigure(0, weight=1)
        
        # 主容器
        main_container = ttk.Frame(parent)
        main_container.grid(row=0, column=0, sticky=(tk.W, tk.E, tk.N, tk.S))
        main_container.columnconfigure(0, weight=1)
        main_container.rowconfigure(0, weight=0)  # 本地签名区域
        main_container.rowconfigure(1, weight=0)  # 工具区域
        main_container.rowconfigure(2, weight=1)  # 说明区域占满剩余
        
        # ── 本地APK签名 ──
        local_frame = ttk.LabelFrame(main_container, text="本地 APK 签名", padding="10")
        local_frame.grid(row=0, column=0, sticky=(tk.W, tk.E), pady=5)
        local_frame.columnconfigure(1, weight=1)
        
        # 提示使用主界面已选的APK
        ttk.Label(local_frame, text="使用主界面选择的APK文件", foreground="gray").grid(row=0, column=0, columnspan=3, sticky=tk.W, padx=5, pady=5)
        self.local_apk_path_label = ttk.Label(local_frame, text="当前APK: 未选择", foreground="blue", wraplength=700)
        self.local_apk_path_label.grid(row=1, column=0, columnspan=3, sticky=tk.W, padx=5, pady=5)
        
        # 绑定主界面apk_path变化，自动更新显示
        self.local_apk_var = tk.StringVar()
        def update_local_apk_label(*args):
            path = self.apk_path.get()
            self.local_apk_var.set(path)
            if path:
                self.local_apk_path_label.config(text=f"当前APK: {path}", foreground="green")
            else:
                self.local_apk_path_label.config(text="当前APK: 未选择", foreground="blue")
        self.apk_path.trace_add("write", update_local_apk_label)
        
        ttk.Label(local_frame, text="签名方案:").grid(row=2, column=0, sticky=tk.W, padx=5, pady=5)
        self.local_scheme_var = tk.StringVar(value="v2+v3+v4")
        scheme_combo = ttk.Combobox(local_frame, textvariable=self.local_scheme_var, 
                                    values=["v1", "v2", "v2+v3", "v2+v3+v4", "v4"], 
                                    state="readonly", width=15)
        scheme_combo.grid(row=2, column=1, sticky=tk.W, padx=5, pady=5)
        
        ttk.Label(local_frame, text="密钥库:").grid(row=3, column=0, sticky=tk.W, padx=5, pady=5)
        self.local_keystore_var = tk.StringVar()
        ttk.Entry(local_frame, textvariable=self.local_keystore_var, state="readonly").grid(row=3, column=1, sticky=(tk.W, tk.E), padx=5, pady=5)
        ttk.Button(local_frame, text="浏览...", command=self._browse_local_keystore).grid(row=3, column=2, padx=5, pady=5)
        
        ttk.Checkbutton(local_frame, text="自动生成测试密钥", variable=self.auto_generate_key).grid(row=4, column=0, columnspan=3, sticky=tk.W, padx=5, pady=5)
        
        # 签名按钮
        btn_frame = ttk.Frame(local_frame)
        btn_frame.grid(row=5, column=0, columnspan=3, pady=10)
        
        ttk.Button(btn_frame, text="修改内容+签名", 
                   command=lambda: self._local_full_process(), 
                   width=20).pack(side=tk.LEFT, padx=5)
        ttk.Button(btn_frame, text="快速 快速签名替换", 
                   command=lambda: self._local_quick_sign(), 
                   width=20).pack(side=tk.LEFT, padx=5)
        
        # ── 签名工具 ──
        tools_frame = ttk.LabelFrame(main_container, text="签名工具", padding="10")
        tools_frame.grid(row=1, column=0, sticky=(tk.W, tk.E), pady=5)
        
        ttk.Button(tools_frame, text="验证签名", 
                   command=self._verify_apk_signature, 
                   width=15).pack(side=tk.LEFT, padx=5)
        ttk.Button(tools_frame, text="签名对比", 
                   command=self._choose_and_compare_signatures, 
                   width=15).pack(side=tk.LEFT, padx=5)
        
        # ── 说明 ──
        help_frame = ttk.LabelFrame(main_container, text="说明", padding="10")
        help_frame.grid(row=2, column=0, sticky=(tk.W, tk.E), pady=5)
        
        help_text = """本地签名功能：不连接ADB设备时，直接使用主界面选择的APK文件进行重签名。
• 修改内容+签名：反编译APK，修改内容后重新打包并签名
• 快速签名替换：不解包，直接去除原签名并重新签名
• 支持 V1/V2/V3/V4 签名方案"""
        ttk.Label(help_frame, text=help_text, justify=tk.LEFT, wraplength=650).pack(anchor=tk.W)
    
    def _browse_local_apk(self):
        """浏览本地APK文件（已废弃，使用主界面文件选择）"""
        pass
    
    def _browse_local_keystore(self):
        """浏览密钥库文件"""
        path = filedialog.askopenfilename(
            title="选择密钥库",
            filetypes=[("JKS/Keystore", "*.jks *.keystore"), ("所有文件", "*.*")]
        )
        if path:
            self.local_keystore_var.set(path)
            self.keystore_path.set(path)
    
    def _snapshot_signing_config(self):
        """在主线程快照签名配置，后台任务不得读取 Tk 变量。"""
        return {
            'auto_generate': bool(self.auto_generate_key.get()),
            'keystore_path': self.keystore_path.get() or None,
            'alias': self.alias.get(),
            'password': self.password.get(),
        }

    def _local_full_process(self):
        """本地完整处理在后台执行，避免解包、对齐和签名阻塞界面。"""
        apk = self.local_apk_var.get()
        if not apk:
            messagebox.showwarning("提示", "请先选择 APK 文件")
            return
        if getattr(self, '_local_signing_running', False):
            messagebox.showinfo("提示", "已有本地完整签名任务正在执行")
            return
        scheme = self.local_scheme_var.get()
        config = self._snapshot_signing_config()
        self._local_signing_running = True
        self.status_var.set("正在修改内容并签名...")
        self.progress.start()
        threading.Thread(target=self._do_local_full_process,
                         args=(apk, scheme, config), daemon=True).start()

    def _do_local_full_process(self, apk, scheme, config):
        try:
            keystore = self._get_keystore(config=config)
            final = self._full_process(apk, keystore=keystore, show_completion=True,
                                       scheme=scheme, config=config)
            self.root.after(0, lambda name=Path(final).name: self.status_var.set(f"签名完成: {name}"))
        except Exception as exc:
            self.log(f"本地完整签名失败: {exc}", "ERROR")
            self.root.after(0, lambda: self.status_var.set("签名失败"))
            self.root.after(0, lambda msg=str(exc): self._show_error_dialog("签名失败", msg))
        finally:
            self._local_signing_running = False
            self.root.after(0, self.progress.stop)
    
    def _local_quick_sign(self):
        """本地快速签名替换（后台线程执行）"""
        apk = self.local_apk_var.get()
        if not apk:
            messagebox.showwarning("提示", "请先选择 APK 文件")
            return
        if getattr(self, '_quick_sign_running', False):
            messagebox.showinfo("提示", "已有快速签名任务正在执行")
            return
        
        # 所有 Tk 配置在主线程快照，后台只执行命令和文件操作。
        config = (self.keystore_path.get() or None, self.local_scheme_var.get(),
                  self.alias.get(), self.password.get())
        self._quick_sign_running = True
        thread = threading.Thread(target=self._quick_sign_replace, args=(apk, *config))
        thread.daemon = True
        thread.start()
    
    def _quick_sign_replace(self, apk_path, keystore_path=None, scheme="v2+v3+v4", alias="testkey", password="123456"):
        """快速签名替换（不解包，直接去除原签名+重新签名）"""
        try:
            self.root.after(0, lambda: self.status_var.set("正在快速签名替换..."))
            self.root.after(0, self.progress.start)
            self.log("[+] 快速签名替换（不解包）", "INFO")
            
            apk_path = Path(apk_path)
            if not apk_path.exists():
                self.root.after(0, lambda: self.status_var.set("快速签名失败：APK 文件不存在"))
                self.root.after(0, lambda msg=str(apk_path): self._show_error_dialog("错误", f"APK文件不存在: {msg}"))
                return
            
            # 使用 QuickSignReplacer 执行快速签名替换
            from quick_sign_replace import QuickSignReplacer
            
            # 创建工作目录
            work_dir = self.work_dir / "quick_sign"
            work_dir.mkdir(parents=True, exist_ok=True)
            
            replacer = QuickSignReplacer(work_dir, tool_paths=self.tools.tool_paths)
            
            # 执行快速签名替换
            result = replacer.quick_replace(
                original_apk=apk_path,
                keystore_path=keystore_path,
                alias=alias,
                password=password,
                scheme=scheme
            )
            
            # quick_replace 返回 (final_apk, md5_info)
            if isinstance(result, tuple) and len(result) == 2:
                final_apk, md5_info = result
            else:
                final_apk = result
                md5_info = []
            
            if final_apk and Path(final_apk).exists():
                # 打印 MD5 对比到 GUI 日志
                if md5_info:
                    self.log("[INFO] 签名对比 (MD5):", "INFO")
                    for line in md5_info:
                        self.log(line, "INFO")
                
                self.log(f"[OK] 快速签名替换完成: {final_apk}", "SUCCESS")
                self.root.after(0, lambda name=Path(final_apk).name: self.status_var.set(f"快速签名替换完成: {name}"))
                
                # 显示结果对话框
                md5_text = "\n".join(md5_info) if md5_info else ""
                self.root.after(0, lambda text=(
                    f"快速签名替换完成！\n\n原始APK: {apk_path.name}\n"
                    f"新签名APK: {Path(final_apk).name}\n\n文件位置: {final_apk}\n\n{md5_text}"
                ): self._show_info_dialog("完成", text))
            else:
                self.log("[FAIL] 快速签名替换失败", "ERROR")
                self.root.after(0, lambda: self.status_var.set("快速签名替换失败"))
                self.root.after(0, lambda: self._show_error_dialog("错误", "快速签名替换失败，请检查日志"))
                
        except Exception as e:
            self.log(f"[FAIL] 快速签名替换异常: {e}", "ERROR")
            self.root.after(0, lambda: self.status_var.set("快速签名替换异常"))
            self.root.after(0, lambda msg=str(e): self._show_error_dialog("错误", f"快速签名替换失败: {msg}"))
        finally:
            self._quick_sign_running = False
            self.root.after(0, self.progress.stop)
    
    def _verify_apk_signature(self):
        """验证APK签名"""
        apk = self.local_apk_var.get()
        if not apk:
            messagebox.showwarning("提示", "请先选择 APK 文件")
            return
        self._verify_signature(apk)
    
    def _choose_and_compare_signatures(self):
        """选择两个 APK，对比实际签名证书而非仅比较文件哈希。"""
        paths = filedialog.askopenfilenames(title="请选择两个 APK 文件",
                                            filetypes=[("APK 文件", "*.apk"), ("所有文件", "*.*")])
        if len(paths) != 2:
            messagebox.showwarning("提示", "请同时选择两个 APK 文件")
            return
        try:
            scanner = CertScanner(str(self.work_dir / "cert_compare"))
            first, second = (scanner.scan_apk(path) for path in paths)
            result = scanner.compare_apks(first, second)
            detail = "\n".join(result['details'])
            for info in (first, second):
                if info.error:
                    detail += f"\n{info.apk_name}: {info.error}"
            messagebox.showinfo("签名对比", detail)
        except Exception as exc:
            messagebox.showerror("签名对比失败", str(exc))

    def _build_device_tab(self, parent):
        """构建设备连接标签页"""
        parent.columnconfigure(0, weight=1)
        parent.columnconfigure(1, weight=2)
        parent.rowconfigure(0, weight=1)
        parent.rowconfigure(1, weight=1)

        # 左侧：设备列表
        left_frame = ttk.LabelFrame(parent, text="设备列表", padding="5")
        left_frame.grid(row=0, column=0, rowspan=2, sticky=(tk.W, tk.E, tk.N, tk.S), padx=5)
        left_frame.columnconfigure(0, weight=1)
        left_frame.rowconfigure(0, weight=1)

        # 设备列表 Treeview
        columns = ('serial', 'state', 'model')
        self.device_tree = ttk.Treeview(left_frame, columns=columns, show='headings', height=8)
        self.device_tree.heading('serial', text='序列号')
        self.device_tree.heading('state', text='状态')
        self.device_tree.heading('model', text='型号')
        self.device_tree.column('serial', width=120)
        self.device_tree.column('state', width=80)
        self.device_tree.column('model', width=150)
        self.device_tree.grid(row=0, column=0, sticky=(tk.W, tk.E, tk.N, tk.S))
        
        # 滚动条
        vsb = ttk.Scrollbar(left_frame, orient="vertical", command=self.device_tree.yview)
        vsb.grid(row=0, column=1, sticky=(tk.N, tk.S))
        self.device_tree.configure(yscrollcommand=vsb.set)

        # 设备列表按钮
        btn_frame = ttk.Frame(left_frame)
        btn_frame.grid(row=1, column=0, columnspan=2, pady=5)
        
        ttk.Button(btn_frame, text="刷新", command=self._refresh_devices, width=12).pack(side=tk.LEFT, padx=2)
        ttk.Button(btn_frame, text="连接", command=self._connect_device, width=12).pack(side=tk.LEFT, padx=2)
        ttk.Button(btn_frame, text="断开", command=self._disconnect_device, width=12).pack(side=tk.LEFT, padx=2)

        # 右侧：设备详情
        right_frame = ttk.LabelFrame(parent, text="设备详情", padding="10")
        right_frame.grid(row=0, column=1, rowspan=2, sticky=(tk.W, tk.E, tk.N, tk.S), padx=5)
        right_frame.columnconfigure(0, weight=1)
        right_frame.rowconfigure(1, weight=1)

        # 状态指示器
        self.device_status_label = ttk.Label(right_frame, text="未连接", font=("Microsoft YaHei", 12, "bold"), foreground="red")
        self.device_status_label.grid(row=0, column=0, sticky=tk.W, pady=5)

        # 详情文本框
        self.device_info_text = scrolledtext.ScrolledText(right_frame, wrap=tk.WORD, height=10, font=("Consolas", 9))
        self.device_info_text.grid(row=1, column=0, sticky=(tk.W, tk.E, tk.N, tk.S))
        self.device_info_text.insert(tk.END, "点击「刷新」查看已连接设备\n")
        self.device_info_text.config(state="disabled")

    def _build_app_tab(self, parent):
        """构建应用列表标签页"""
        parent.columnconfigure(0, weight=1)
        parent.rowconfigure(2, weight=1)     # 列表区域占满剩余空间

        # 顶部控制栏（包含操作按钮，上移）
        ctrl_frame = ttk.Frame(parent)
        ctrl_frame.grid(row=0, column=0, sticky=(tk.W, tk.E), pady=5)

        # 标签页切换
        self.app_tab_var = tk.StringVar(value="third_party")
        ttk.Radiobutton(ctrl_frame, text="第三方应用", variable=self.app_tab_var, 
                       value="third_party", command=self._switch_app_tab).pack(side=tk.LEFT, padx=5)
        ttk.Radiobutton(ctrl_frame, text="系统预装", variable=self.app_tab_var,
                       value="system", command=self._switch_app_tab).pack(side=tk.LEFT, padx=5)
        ttk.Radiobutton(ctrl_frame, text="德赛应用", variable=self.app_tab_var,
                       value="desay", command=self._switch_app_tab).pack(side=tk.LEFT, padx=5)

        # 搜索框
        ttk.Label(ctrl_frame, text="搜索:").pack(side=tk.LEFT, padx=(20, 5))
        self.app_search_var = tk.StringVar()
        ttk.Entry(ctrl_frame, textvariable=self.app_search_var, width=30).pack(side=tk.LEFT, padx=5)
        ttk.Button(ctrl_frame, text="搜索", command=self._filter_apps, width=4).pack(side=tk.LEFT, padx=2)
        ttk.Button(ctrl_frame, text="扫描", command=self._scan_apps, width=10).pack(side=tk.LEFT, padx=10)

        # 操作按钮（上移到列表上方）
        btn_frame = ttk.Frame(parent)
        btn_frame.grid(row=1, column=0, columnspan=2, sticky=(tk.W, tk.E), pady=5)

        # 左侧：主要操作
        ttk.Button(btn_frame, text="一键处理", command=self._one_click_process, width=15).pack(side=tk.LEFT, padx=5)
        ttk.Button(btn_frame, text="仅导出", command=self._export_only, width=12).pack(side=tk.LEFT, padx=5)
        ttk.Button(btn_frame, text="详情", command=self._show_app_details, width=10).pack(side=tk.LEFT, padx=5)
        
        # 右侧：安装操作（签名完成后启用）
        ttk.Separator(btn_frame, orient=tk.VERTICAL).pack(side=tk.RIGHT, padx=10, fill=tk.Y)
        
        self.btn_install_overwrite = ttk.Button(btn_frame, text="覆盖安装", 
                                                 command=self._install_overwrite_signed, 
                                                 width=15, state="disabled")
        self.btn_install_overwrite.pack(side=tk.RIGHT, padx=5)
        
        self.btn_install_uninstall = ttk.Button(btn_frame, text="卸载后安装", 
                                                 command=self._install_uninstall_signed, 
                                                 width=15, state="disabled")
        self.btn_install_uninstall.pack(side=tk.RIGHT, padx=5)
        
        self.btn_export_signed = ttk.Button(btn_frame, text="导出签名APK", 
                                             command=self._export_signed_apk, 
                                             width=15, state="disabled")
        self.btn_export_signed.pack(side=tk.RIGHT, padx=5)
        
        # 当前签名后的APK路径
        self.signed_apk_path = None
        self.signed_split_paths = []
        self.current_package_name = None

        # 应用列表 Treeview
        columns = ('name', 'package', 'version', 'type', 'path')
        self.app_tree = ttk.Treeview(parent, columns=columns, show='headings', height=12)
        self.app_tree.heading('name', text='应用名称')
        self.app_tree.heading('package', text='包名')
        self.app_tree.heading('version', text='版本')
        self.app_tree.heading('type', text='类型')
        self.app_tree.heading('path', text='路径')
        self.app_tree.column('name', width=100)
        self.app_tree.column('package', width=200)
        self.app_tree.column('version', width=60)
        self.app_tree.column('type', width=60)
        self.app_tree.column('path', width=300)
        self.app_tree.grid(row=2, column=0, rowspan=2, sticky=(tk.W, tk.E, tk.N, tk.S))

        # 滚动条
        vsb = ttk.Scrollbar(parent, orient="vertical", command=self.app_tree.yview)
        vsb.grid(row=2, column=1, rowspan=2, sticky=(tk.N, tk.S))
        self.app_tree.configure(yscrollcommand=vsb.set)

    def _build_backup_tab(self, parent):
        """构建备份还原标签页"""
        parent.columnconfigure(0, weight=1)
        parent.rowconfigure(2, weight=1)  # 给Treeview分配扩展空间

        # 顶部控制栏
        top_frame = ttk.Frame(parent)
        top_frame.grid(row=0, column=0, sticky=(tk.W, tk.E), pady=3)

        ttk.Label(top_frame, text="应用:").pack(side=tk.LEFT, padx=5)
        self.backup_package_var = tk.StringVar()
        self.backup_package_combo = ttk.Combobox(top_frame, textvariable=self.backup_package_var,
                                                   width=30, state="readonly")
        self.backup_package_combo.pack(side=tk.LEFT, padx=5)
        self.backup_package_combo.bind('<<ComboboxSelected>>', lambda _e: self._refresh_backups())
        ttk.Button(top_frame, text="刷新", command=self._refresh_backups, width=10).pack(side=tk.LEFT, padx=10)

        # 操作按钮（紧跟顶部，无额外padding）
        btn_frame = ttk.Frame(parent)
        btn_frame.grid(row=1, column=0, sticky=(tk.W, tk.E), pady=2)

        ttk.Button(btn_frame, text="还原选中", command=self._restore_selected_backup, width=15).pack(side=tk.LEFT, padx=5)
        ttk.Button(btn_frame, text="删除", command=self._delete_selected_backup, width=10).pack(side=tk.LEFT, padx=5)
        ttk.Button(btn_frame, text="清理旧备份", command=self._cleanup_old_backups, width=15).pack(side=tk.LEFT, padx=5)
        
        # 备份列表 Treeview（占据所有剩余空间）
        tree_frame = ttk.Frame(parent)
        tree_frame.grid(row=2, column=0, sticky=(tk.W, tk.E, tk.N, tk.S))
        tree_frame.columnconfigure(0, weight=1)
        tree_frame.rowconfigure(0, weight=1)
        
        columns = ('time', 'device', 'version', 'size', 'actions')
        self.backup_tree = ttk.Treeview(tree_frame, columns=columns, show='headings', height=8)
        self.backup_tree.heading('time', text='备份时间')
        self.backup_tree.heading('device', text='设备')
        self.backup_tree.heading('version', text='版本')
        self.backup_tree.heading('size', text='大小')
        self.backup_tree.heading('actions', text='操作')
        self.backup_tree.column('time', width=150)
        self.backup_tree.column('device', width=120)
        self.backup_tree.column('version', width=80)
        self.backup_tree.column('size', width=80)
        self.backup_tree.column('actions', width=150)
        self.backup_tree.grid(row=0, column=0, sticky=(tk.W, tk.E, tk.N, tk.S))
        
        # 滚动条
        vsb = ttk.Scrollbar(tree_frame, orient="vertical", command=self.backup_tree.yview)
        vsb.grid(row=0, column=1, sticky=(tk.N, tk.S))
        self.backup_tree.configure(yscrollcommand=vsb.set)

        # 自动刷新备份列表
        self.root.after(100, self._refresh_backups)

    def _build_adb_log_tab(self, parent):
        """构建 ADB 操作日志标签页（左右分区：左=普通日志，右=ADB命令输入输出）"""
        parent.columnconfigure(0, weight=1)
        parent.columnconfigure(1, weight=1)
        parent.rowconfigure(0, weight=1)
        
        # 左侧：普通日志
        left_frame = ttk.LabelFrame(parent, text="操作日志", padding="5")
        left_frame.grid(row=0, column=0, sticky=(tk.W, tk.E, tk.N, tk.S), padx=5, pady=5)
        left_frame.columnconfigure(0, weight=1)
        left_frame.rowconfigure(0, weight=1)
        
        self.adb_log_text = scrolledtext.ScrolledText(left_frame, wrap=tk.WORD, height=15, font=("Consolas", 9))
        self.adb_log_text.grid(row=0, column=0, sticky=(tk.W, tk.E, tk.N, tk.S))
        self.adb_log_text.tag_config("INFO", foreground="blue")
        self.adb_log_text.tag_config("SUCCESS", foreground="green")
        self.adb_log_text.tag_config("ERROR", foreground="red")
        self.adb_log_text.tag_config("WARNING", foreground="orange")
        self.adb_log_text.tag_config("ADB", foreground="purple")
        
        # 右侧：ADB命令输入输出
        right_frame = ttk.LabelFrame(parent, text="ADB 命令", padding="5")
        right_frame.grid(row=0, column=1, sticky=(tk.W, tk.E, tk.N, tk.S), padx=5, pady=5)
        right_frame.columnconfigure(0, weight=1)
        right_frame.rowconfigure(0, weight=1)
        
        self.adb_cmd_text = scrolledtext.ScrolledText(right_frame, wrap=tk.WORD, height=15, font=("Consolas", 9))
        self.adb_cmd_text.grid(row=0, column=0, sticky=(tk.W, tk.E, tk.N, tk.S))
        self.adb_cmd_text.tag_config("CMD", foreground="blue")
        self.adb_cmd_text.tag_config("OUT", foreground="green")
        self.adb_cmd_text.tag_config("ERR", foreground="red")
        
        # 底部按钮栏
        btn_frame = ttk.Frame(parent)
        btn_frame.grid(row=1, column=0, columnspan=2, sticky=(tk.W, tk.E), pady=5)
        ttk.Button(btn_frame, text="清空日志", command=self._clear_adb_log, width=12).pack(side=tk.LEFT, padx=5)
        ttk.Button(btn_frame, text="清空命令", command=self._clear_adb_cmd_log, width=12).pack(side=tk.LEFT, padx=5)

    def _adb_log(self, message, level="INFO"):
        """ADB 专用日志输出（线程安全）"""
        try:
            timestamp = datetime.now().strftime("%H:%M:%S")
            # 使用 after 确保在主线程中更新 UI
            self.root.after(0, lambda: self._do_adb_log(timestamp, message, level))
        except Exception:
            pass

    def _on_notebook_tab_changed(self, event):
        """Notebook 页签切换事件处理"""
        notebook = event.widget
        current_tab = notebook.tab(notebook.select(), "text")
        
        # 切换到备份还原页签时自动刷新列表
        if current_tab == "备份还原":
            self._refresh_backups()

    def _do_adb_log(self, timestamp, message, level):
        """实际执行 ADB 日志插入（必须在主线程调用）"""
        try:
            if hasattr(self, 'adb_log_text') and self.adb_log_text:
                self.adb_log_text.insert(tk.END, f"[{timestamp}] [{level}] {message}\n", level)
                self.adb_log_text.see(tk.END)
        except Exception:
            pass

    def _clear_adb_log(self):
        """清空 ADB 日志"""
        self.adb_log_text.delete(1.0, tk.END)

    def _clear_adb_cmd_log(self):
        """清空 ADB 命令日志"""
        if hasattr(self, 'adb_cmd_text') and self.adb_cmd_text:
            self.adb_cmd_text.delete(1.0, tk.END)

    def _adb_cmd_log(self, cmd, stdout, stderr, returncode):
        """记录 ADB 命令执行到右侧面板"""
        try:
            self.root.after(0, lambda: self._do_adb_cmd_log(cmd, stdout, stderr, returncode))
        except Exception:
            pass

    def _do_adb_cmd_log(self, cmd, stdout, stderr, returncode):
        """实际写入 ADB 命令面板（主线程）"""
        try:
            if hasattr(self, 'adb_cmd_text') and self.adb_cmd_text:
                self.adb_cmd_text.insert(tk.END, f"$ {' '.join(cmd)}\n", "CMD")
                if stdout:
                    self.adb_cmd_text.insert(tk.END, f"{stdout}\n", "OUT")
                if stderr:
                    self.adb_cmd_text.insert(tk.END, f"{stderr}\n", "ERR")
                self.adb_cmd_text.insert(tk.END, f"[rc={returncode}]\n{'='*40}\n", "OUT")
                self.adb_cmd_text.see(tk.END)
        except Exception:
            pass

    # ────────────────────────────────────────
    # ADB 设备操作
    # ────────────────────────────────────────

    def _get_shared_adb_serial(self):
        """兼容获取 ADB 页面与设备管理器中的选择，并同步为同一设备。"""
        manager_serial = (
            self.adb_manager.selected_device if self.adb_manager else None
        )
        serial = manager_serial or self.selected_device
        if serial:
            serial = str(serial)
            self.selected_device = serial
            if self.adb_manager:
                self.adb_manager.selected_device = serial
            return serial
        return None

    def _refresh_devices(self):
        """后台刷新 ADB 设备，避免命令超时阻塞界面。"""
        if not self.adb_manager:
            self._adb_log("ADB 模块未加载", "ERROR")
            return
        if getattr(self, '_devices_refreshing', False):
            return
        self._devices_refreshing = True
        self._adb_log("刷新设备列表...")
        threading.Thread(target=self._do_refresh_devices, daemon=True).start()

    def _do_refresh_devices(self):
        try:
            devices = self.adb_manager.list_devices()
            auto_info = None
            if self._get_shared_adb_serial() is None:
                first = next((dev for dev in devices if dev.is_ready), None)
                if first:
                    self.adb_manager.select_device(first.serial)
                    auto_info = self.adb_manager.get_device_info()
            self.root.after(0, lambda: self._populate_devices(devices, auto_info))
        except Exception as exc:
            self._adb_log(f"刷新失败: {exc}", "ERROR")
        finally:
            self._devices_refreshing = False

    def _populate_devices(self, devices, auto_info=None):
        self.device_tree.delete(*self.device_tree.get_children())
        for dev in devices:
            state_text = {'device': '[已连接]', 'unauthorized': '[未授权]', 'offline': '[离线]'}.get(dev.state, dev.state)
            self.device_tree.insert('', tk.END, values=(dev.serial, state_text, dev.model))
            if dev.state == 'unauthorized':
                self._adb_log(f"设备 {dev.serial} 未授权，请在设备上点击「允许」", "WARNING")
        self._adb_log(f"发现 {len(devices)} 个设备")
        # APK 页刷新后，同步根证书页的设备下拉列表。
        self._cert_populate_root_devices(devices)
        if auto_info is not None and self.adb_manager.selected_device:
            serial = self.adb_manager.selected_device
            self.selected_device = serial
            self._update_device_ui_connected(serial, auto_info)
            for item_id in self.device_tree.get_children():
                if self.device_tree.item(item_id, 'values')[0] == serial:
                    self.device_tree.selection_set(item_id)
                    self.device_tree.see(item_id)
                    break

    def _connect_device(self):
        """连接选中设备"""
        selection = self.device_tree.selection()
        if not selection:
            messagebox.showwarning("提示", "请先选择设备")
            return
        
        item = self.device_tree.item(selection[0])
        values = item['values']
        serial = values[0]
        state_text = values[1] if len(values) > 1 else ""
        
        # USB已连接设备直接复用，不走select_device验证
        if '已连接' in state_text:
            self._adb_log(f"USB设备 {serial} 已连接，直接复用")
            self.adb_manager.selected_device = str(serial)
            self.selected_device = str(serial)
            self._update_device_ui_connected(serial)
            return
        
        # 网络ADB或其他状态：走标准连接流程
        try:
            self.adb_manager.select_device(str(serial))
            self.selected_device = str(serial)
            self._update_device_ui_connected(serial)
            
        except Exception as e:
            self._adb_log(f"标准连接失败，尝试降级处理: {e}", "WARNING")
            # 降级：直接设置selected_device
            try:
                self.adb_manager.selected_device = str(serial)
                self.selected_device = str(serial)
                info = self.adb_manager.get_device_info()
                self._update_device_ui_connected(serial, info)
                self._adb_log(f"降级连接成功: {serial}", "SUCCESS")
            except Exception as e2:
                self._adb_log(f"连接失败: {e2}", "ERROR")
                messagebox.showerror("错误", f"连接设备失败: {e2}")

    def _update_device_ui_connected(self, serial, info=None):
        """更新设备连接后的UI状态"""
        serial = str(serial)
        self.selected_device = serial
        if self.adb_manager:
            self.adb_manager.selected_device = serial
        if info is None:
            try:
                info = self.adb_manager.get_device_info()
            except Exception:
                info = {}
        
        self.device_status_label.config(text=f"[已连接]: {serial}", foreground="green")
        
        self.device_info_text.config(state="normal")
        self.device_info_text.delete(1.0, tk.END)
        
        for key, value in info.items():
            self.device_info_text.insert(tk.END, f"{key}: {value}\n")
        
        self.device_info_text.config(state="disabled")
        self._adb_log(f"已连接设备: {serial}", "SUCCESS")
        self.status_var.set(f"已连接: {info.get('model', serial)}")
        
        # 同步更新根证书页与调试符页的设备状态。
        self._cert_update_root_device_status()
        if hasattr(self, 'debug_symbol_tab'):
            self.debug_symbol_tab.refresh_device_status()

    def _disconnect_device(self):
        """断开当前设备"""
        self.selected_device = None
        if self.adb_manager:
            self.adb_manager.selected_device = None
        
        self.device_status_label.config(text="[未连接]", foreground="red")
        self.device_info_text.config(state="normal")
        self.device_info_text.delete(1.0, tk.END)
        self.device_info_text.insert(tk.END, "点击「刷新」查看已连接设备\n")
        self.device_info_text.config(state="disabled")
        
        self._adb_log("已断开设备连接")
        self.status_var.set("就绪")
        
        # 同步更新根证书页与调试符页的设备状态。
        self._cert_update_root_device_status()
        if hasattr(self, 'debug_symbol_tab'):
            self.debug_symbol_tab.refresh_device_status()

    def _on_top_notebook_changed(self, event):
        """顶级页签切换事件"""
        notebook = event.widget
        current_tab = notebook.tab(notebook.select(), "text")
        
        # 切换到证书扫描页时更新设备状态
        if current_tab == "证书扫描":
            self._cert_update_root_device_status()
        elif current_tab == "调试符":
            self.debug_symbol_tab.refresh_device_status()

    # ────────────────────────────────────────
    # ADB 应用操作
    # ────────────────────────────────────────

    def _scan_apps(self):
        """后台扫描应用，完成后统一刷新列表。"""
        if not self.adb_manager or not self.adb_manager.selected_device:
            messagebox.showwarning("提示", "请先连接设备")
            return
        if getattr(self, '_apps_scanning', False):
            return
        self._apps_scanning = True
        self._adb_log("扫描车机应用...")
        threading.Thread(target=self._do_scan_apps, daemon=True).start()

    def _do_scan_apps(self):
        try:
            packages = self.adb_manager.scan_packages()
            self.root.after(0, lambda: self._apply_scanned_packages(packages))
        except Exception as exc:
            self._adb_log(f"扫描失败: {exc}", "ERROR")
            self.root.after(0, lambda msg=str(exc): messagebox.showerror("错误", f"扫描应用失败: {msg}"))
        finally:
            self._apps_scanning = False

    def _apply_scanned_packages(self, packages):
        self.scanned_packages = packages
        self._adb_log(f"扫描完成: {len(packages)} 个应用")
        self._refresh_app_tree()

    def _refresh_app_tree(self):
        """刷新应用列表显示"""
        self.app_tree.delete(*self.app_tree.get_children())
        
        filter_type = self.app_tab_var.get()
        keyword = self.app_search_var.get().lower()
        
        for pkg in self.scanned_packages:
            # 类型过滤
            if filter_type == "system" and pkg.app_type != "SYSTEM":
                continue
            if filter_type == "third_party" and pkg.app_type != "THIRD_PARTY":
                continue
            if filter_type == "desay":
                apk_path = pkg.apk_path.lower()
                if '/sv' not in apk_path or not apk_path.endswith('.apk'):
                    continue
            
            # 关键词过滤
            if keyword and keyword not in pkg.name.lower() and keyword not in pkg.apk_path.lower():
                continue
            
            display_name = pkg.name.split('.')[-1] if pkg.name else ""
            type_text = "德赛" if filter_type == "desay" else ("系统" if pkg.app_type == "SYSTEM" else "第三方")
            
            self.app_tree.insert('', tk.END, values=(
                display_name, pkg.name, pkg.version, type_text, pkg.apk_path
            ))

    def _switch_app_tab(self):
        """切换应用标签页"""
        self._refresh_app_tree()

    def _filter_apps(self):
        """过滤应用"""
        self._refresh_app_tree()

    def _show_app_details(self):
        selection = self.app_tree.selection()
        if not selection:
            messagebox.showwarning("提示", "请先选择应用")
            return
        package_name = self.app_tree.item(selection[0])['values'][1]
        threading.Thread(target=self._do_show_app_details, args=(package_name,), daemon=True).start()

    def _do_show_app_details(self, package_name):
        try:
            details = self.adb_manager.get_package_details(package_name)
            for pkg in self.scanned_packages:
                if pkg.name == package_name:
                    pkg.version = details.get('version_name', '')
                    pkg.version_code = details.get('version_code', '')
                    break
            self.root.after(0, self._refresh_app_tree)
            info = f"包名: {package_name}\n" + ''.join(f"{key}: {value}\n" for key, value in details.items())
            self.root.after(0, lambda text=info: messagebox.showinfo("应用详情", text))
        except Exception as exc:
            self._adb_log(f"获取详情失败: {exc}", "ERROR")
            self.root.after(0, lambda msg=str(exc): messagebox.showerror("详情失败", msg))

    def _export_only(self):
        """后台导出选中应用，避免大批量 Split 阻塞界面。"""
        if self.app_tab_var.get() == "desay":
            self._export_sv_only()
            return
        selection = self.app_tree.selection()
        if not selection:
            messagebox.showwarning("提示", "请先选择应用")
            return
        package_name = self.app_tree.item(selection[0])['values'][1]
        self._adb_log(f"导出应用: {package_name}")
        threading.Thread(target=self._do_export_only, args=(package_name,), daemon=True).start()

    def _do_export_only(self, package_name):
        try:
            result = self.adb_manager.export_apk(package_name, self.work_dir)
            if result.success:
                self._adb_log(f"导出成功: {result.base_apk}", "SUCCESS")
                message = f"APK 整组已导出到:\n{result.output_dir}\n共 {1 + len(result.splits)} 个文件"
                self.root.after(0, lambda text=message: messagebox.showinfo("导出成功", text))
            else:
                self._adb_log(f"导出失败: {result.error}", "ERROR")
                self.root.after(0, lambda msg=result.error: messagebox.showerror("导出失败", msg))
        except Exception as exc:
            self._adb_log(f"导出异常: {exc}", "ERROR")
            self.root.after(0, lambda msg=str(exc): messagebox.showerror("导出异常", msg))

    def _export_sv_only(self):
        """后台批量导出路径包含 /sv 的全部 APK。"""
        if not self.adb_manager or not self.adb_manager.selected_device:
            messagebox.showwarning("提示", "请先连接设备")
            return
        output_dir = filedialog.askdirectory(title="选择 SV APK 导出目录", initialdir=str(self.work_dir))
        if not output_dir:
            return
        self._adb_log("获取安装包列表：adb shell pm list packages -f")
        threading.Thread(target=self._do_export_sv_only, args=(output_dir,), daemon=True).start()

    def _do_export_sv_only(self, output_dir):
        try:
            result = self.adb_manager.export_sv_apks(output_dir)
            for path in result['local_paths']:
                self._adb_log(f"SV APK 导出成功: {path}", "SUCCESS")
            for error in result['errors']:
                self._adb_log(f"SV APK 导出失败: {error}", "ERROR")
            summary = (f"共找到 {result['total']} 个 SV APK。\n成功 {result['success_count']} 个，"
                       f"失败 {result['fail_count']} 个。\n\n目标目录：\n{result['output_dir']}")
            self._adb_log(f"SV APK 导出完成：成功 {result['success_count']} 个，失败 {result['fail_count']} 个")
            if result['total'] == 0:
                self.root.after(0, lambda: messagebox.showinfo("结果", "未找到 SV 相关 APK"))
            elif result['fail_count']:
                self.root.after(0, lambda text=summary: messagebox.showwarning("导出完成", text))
            else:
                self.root.after(0, lambda text=summary: messagebox.showinfo("导出完成", text))
        except Exception as exc:
            self._adb_log(f"SV APK 导出异常: {exc}", "ERROR")
            self.root.after(0, lambda msg=str(exc): messagebox.showerror("导出失败", msg))

    def _one_click_process(self):
        """一键处理：导出 → 备份 → 签名 → 安装"""
        selection = self.app_tree.selection()
        if not selection:
            messagebox.showwarning("提示", "请先选择应用")
            return
        
        item = self.app_tree.item(selection[0])
        package_name = item['values'][1]
        
        self._adb_log(f"开始一键处理: {package_name}")
        
        if getattr(self, '_one_click_running', False):
            messagebox.showinfo("提示", "已有一键处理任务正在执行")
            return
        self._one_click_running = True
        config = self._snapshot_signing_config()
        # 导出、备份和签名均在后台线程执行。
        thread = threading.Thread(target=self._do_one_click_process, args=(package_name, config))
        thread.daemon = True
        thread.start()

    def _do_one_click_process(self, package_name, config):
        """一键处理的后台线程：导出 → 备份 → 签名"""
        # 禁用安装按钮（开始新流程时重置）
        self.root.after(0, self._disable_install_buttons)
        
        try:
            # 1. 导出 APK
            self._adb_log(f"[1/4] 导出 APK...")
            export_result = self.adb_manager.export_apk(package_name, self.work_dir)
            if not export_result.success:
                self._adb_log(f"导出失败: {export_result.error}", "ERROR")
                self._one_click_running = False
                self.root.after(0, lambda msg=export_result.error: self._show_error_dialog("导出失败", msg))
                return
            
            self._adb_log(f"  OK 导出成功: {export_result.base_apk}", "SUCCESS")
            
            # 2. 自动备份
            self._adb_log(f"[2/4] 创建备份...")
            device_info = self.adb_manager.get_device_info()
            backup_result = self.backup_manager.create_backup_from_export(export_result, device_info)
            if backup_result.success:
                self._adb_log(f"  OK 备份完成: {backup_result.backup_dir}", "SUCCESS")
            else:
                self._adb_log(f"  警告: 备份失败: {backup_result.message}", "WARNING")
                # 继续执行签名，不阻塞流程
            
            # 3. 使用进入任务时快照的配置；base 与全部 Split 使用同一密钥。
            self._adb_log(f"[3/4] 执行签名...")
            base_apk = export_result.base_apk
            split_apks = list(export_result.splits)
            self._run_sign_and_install(base_apk, split_apks, package_name, config)
            
        except Exception as e:
            self._one_click_running = False
            self._adb_log(f"一键处理失败: {e}", "ERROR")
            self.root.after(0, lambda msg=str(e): self._show_error_dialog("错误", f"一键处理失败: {msg}"))

    def _run_sign_and_install(self, base_apk, split_apks, package_name, config):
        """后台使用同一密钥重签 base 和全部 Split；任一失败则不开放安装。"""
        try:
            self.root.after(0, lambda: self.apk_path.set(base_apk))
            scheme, _, _, _ = self._detect_apk_scheme_value(base_apk)
            keystore = self._get_keystore(config=config)
            resigned_apk = self._full_process(base_apk, keystore=keystore, show_completion=False,
                                              scheme=scheme, config=config)
            if not resigned_apk or not Path(resigned_apk).is_file():
                raise RuntimeError("base APK 签名后文件不存在")
            resigned_splits = []
            for split in split_apks:
                signed_split = self._full_process(split, keystore=keystore, show_completion=False,
                                                  scheme=scheme, config=config)
                if not signed_split or not Path(signed_split).is_file():
                    raise RuntimeError(f"Split APK 签名失败: {split}")
                resigned_splits.append(str(signed_split))
                self._adb_log(f"  OK Split 签名完成: {signed_split}", "SUCCESS")
            self._adb_log(f"  OK 签名完成: {resigned_apk}", "SUCCESS")
            self.root.after(0, lambda base=str(resigned_apk), splits=list(resigned_splits), package=package_name:
                            self._apply_sign_and_install_result(base, splits, package))
            
        except Exception as e:
            self._adb_log(f"签名失败: {e}", "ERROR")
            self.root.after(0, lambda: self.status_var.set("签名失败"))
            self.root.after(0, lambda msg=str(e): self._show_error_dialog("错误", f"签名失败: {msg}"))
        finally:
            self._one_click_running = False

    def _apply_sign_and_install_result(self, resigned_apk, resigned_splits, package_name):
        """主线程回写签名结果并开放安装、导出按钮。"""
        self.signed_apk_path = resigned_apk
        self.signed_split_paths = resigned_splits
        self.current_package_name = package_name
        self._enable_install_buttons()
        self._adb_log("[4/4] 签名完成，可使用右侧安装按钮进行操作", "SUCCESS")
        self.status_var.set(f"签名完成: {Path(resigned_apk).name}")

    def _enable_install_buttons(self):
        """启用安装操作按钮"""
        try:
            self.btn_install_overwrite.config(state="normal")
            self.btn_install_uninstall.config(state="normal")
            self.btn_export_signed.config(state="normal")
        except Exception:
            pass
    
    def _disable_install_buttons(self):
        """禁用安装操作按钮"""
        try:
            self.btn_install_overwrite.config(state="disabled")
            self.btn_install_uninstall.config(state="disabled")
            self.btn_export_signed.config(state="disabled")
        except Exception:
            pass
    
    def _install_overwrite_signed(self):
        """覆盖安装已签名的APK"""
        if not self.signed_apk_path or not Path(self.signed_apk_path).exists():
            messagebox.showwarning("提示", "请先执行一键处理完成签名")
            return
        self._disable_install_buttons()
        thread = threading.Thread(target=self._do_install,
                                  args=("overwrite", self.signed_apk_path, None, list(self.signed_split_paths)),
                                  daemon=True)
        thread.start()
    
    def _install_uninstall_signed(self):
        """卸载后安装已签名的APK"""
        if not self.signed_apk_path or not Path(self.signed_apk_path).exists():
            messagebox.showwarning("提示", "请先执行一键处理完成签名")
            return
        if not self.current_package_name:
            messagebox.showwarning("提示", "无法获取包名")
            return
        self._disable_install_buttons()
        thread = threading.Thread(target=self._do_install,
                                  args=("uninstall", self.signed_apk_path, self.current_package_name,
                                        list(self.signed_split_paths)), daemon=True)
        thread.start()
    
    def _export_signed_apk(self):
        """导出已签名的APK到指定位置"""
        if not self.signed_apk_path or not Path(self.signed_apk_path).exists():
            messagebox.showwarning("提示", "请先执行一键处理完成签名")
            return
        
        # 弹出保存对话框
        from tkinter import filedialog
        dest = filedialog.asksaveasfilename(
            title="保存签名后的APK",
            defaultextension=".apk",
            initialfile=Path(self.signed_apk_path).name,
            filetypes=[("APK 文件", "*.apk"), ("所有文件", "*.*")]
        )
        if dest:
            dest_path = Path(dest)
            shutil.copy2(self.signed_apk_path, dest_path)
            exported = [dest_path]
            for split in self.signed_split_paths:
                split_dest = dest_path.parent / Path(split).name
                shutil.copy2(split, split_dest)
                exported.append(split_dest)
            self._adb_log(f"签名 APK 整组已导出，共 {len(exported)} 个文件", "SUCCESS")
            messagebox.showinfo("导出成功", f"已导出 base 及 Split，共 {len(exported)} 个文件。\n保存目录:\n{dest_path.parent}")

    def _show_install_dialog(self, apk_path, package_name):
        """显示安装方式选择对话框（已废弃，使用右侧按钮替代）"""
        pass

    def _do_install(self, mode, apk_path, package_name=None, splits=None):
        """后台执行安装，所有 Tk 更新通过主线程调度。"""
        self._adb_log(f"[5/5] 安装测试...")
        
        try:
            if mode == "overwrite":
                result = self.install_manager.install_overwrite(apk_path, splits)
            else:
                result = self.install_manager.install_uninstall_then_install(package_name, apk_path, splits)
            
            # 解析结果
            if result.status == "signature_conflict":
                self._adb_log(f"  OK 签名验证拒绝正常 ({result.code})", "SUCCESS")
                self.root.after(0, lambda: messagebox.showinfo("验证通过", 
                    "签名不匹配，安装被拒绝。\n\n这是预期行为，说明签名验证机制工作正常。"))
            elif result.status == "success":
                self._adb_log(f"  警告: APK 安装成功，签名验证可能被绕过", "WARNING")
                self.root.after(0, lambda: messagebox.showwarning("异常", 
                    "APK 被成功安装，可能存在签名验证绕过风险！"))
            else:
                self._adb_log(f"  X 安装失败: {result.message}", "ERROR")
                # 打印原始 ADB 输出到日志，便于调试
                if result.raw_output:
                    raw_lines = result.raw_output.strip().split('\n')
                    for line in raw_lines[:10]:  # 最多打印10行，避免刷屏
                        self._adb_log(f"    > {line}", "ERROR")
                self.root.after(0, lambda: messagebox.showerror("安装失败", result.message))
        
        except Exception as e:
            self._adb_log(f"安装异常: {e}", "ERROR")
            self.root.after(0, lambda msg=str(e): messagebox.showerror("安装异常", msg))
        finally:
            self.root.after(0, self._enable_install_buttons)

    # ────────────────────────────────────────
    # 备份操作
    # ────────────────────────────────────────

    def _refresh_backups(self):
        """刷新备份列表"""
        self.backup_tree.delete(*self.backup_tree.get_children())
        
        package = self.backup_package_var.get()
        all_backups = self.backup_manager.list_backups()
        packages = sorted({b.package_name for b in all_backups if b.package_name})
        self.backup_package_combo.configure(values=packages)
        if package and package not in packages:
            package = ''
            self.backup_package_var.set('')
        backups = self.backup_manager.list_backups(package) if package else all_backups
        
        for b in backups:
            # 使用 tags 存储 backup_dir，选中时可直接获取
            self.backup_tree.insert(
                '', tk.END,
                values=(
                    b.display_time, b.device_model, b.version_name, b.display_size, b.package_name
                ),
                tags=(b.backup_dir,)
            )
        
        self._adb_log(f"备份列表: {len(backups)} 个")

    def _restore_selected_backup(self):
        """还原选中的备份"""
        selection = self.backup_tree.selection()
        if not selection:
            messagebox.showwarning("提示", "请先选择备份")
            return
        
        # 从 tags 获取 backup_dir
        item = self.backup_tree.item(selection[0])
        backup_dir = item['tags'][0] if item.get('tags') else None
        if not backup_dir:
            messagebox.showerror("错误", "无法获取备份路径")
            return
        
        # 获取备份信息
        backup_info = self.backup_manager.get_backup(backup_dir)
        if not backup_info:
            messagebox.showerror("错误", "备份信息无效或已损坏")
            return
        
        if not messagebox.askyesno(
            "确认还原",
            f"确定要还原此备份？\n\n"
            f"应用: {backup_info.package_name}\n"
            f"版本: {backup_info.version_name}\n"
            f"设备: {backup_info.device_model}\n"
            f"时间: {backup_info.display_time}"
        ):
            return
        
        self._adb_log(f"开始还原备份: {backup_info.package_name}")
        
        # 在后台线程执行还原
        thread = threading.Thread(
            target=self._do_restore,
            args=(backup_dir, backup_info.package_name)
        )
        thread.daemon = True
        thread.start()
    
    def _do_restore(self, backup_dir: str, package_name: str):
        """执行还原的后台线程"""
        try:
            result = self.backup_manager.restore_backup(
                backup_dir,
                self.install_manager
            )
            
            if result.success:
                self._adb_log(f"还原成功: {result.message}", "SUCCESS")
                self.root.after(0, lambda: messagebox.showinfo(
                    "还原成功",
                    f"应用 {package_name} 已还原\n\n{result.message}"
                ))
            else:
                self._adb_log(f"还原失败: {result.message}", "ERROR")
                # 打印原始安装输出到日志，便于调试和取证
                if result.install_output:
                    self._adb_log("=== ADB 原始输出 ===", "ERROR")
                    raw_lines = result.install_output.strip().split('\n')
                    for line in raw_lines:
                        self._adb_log(f"  {line}", "ERROR")
                    self._adb_log("=== 原始输出结束 ===", "ERROR")
                self.root.after(0, lambda: messagebox.showerror(
                    "还原失败",
                    f"应用 {package_name} 还原失败\n\n{result.message}"
                ))
        except Exception as e:
            self._adb_log(f"还原异常: {e}", "ERROR")
            self.root.after(0, lambda msg=str(e): messagebox.showerror("错误", f"还原异常: {msg}"))

    def _delete_selected_backup(self):
        """删除选中的备份"""
        selection = self.backup_tree.selection()
        if not selection:
            messagebox.showwarning("提示", "请先选择备份")
            return
        
        # 从 tags 获取 backup_dir
        item = self.backup_tree.item(selection[0])
        backup_dir = item['tags'][0] if item.get('tags') else None
        if not backup_dir:
            messagebox.showerror("错误", "无法获取备份路径")
            return
        
        # 获取备份信息用于确认
        backup_info = self.backup_manager.get_backup(backup_dir)
        pkg_name = backup_info.package_name if backup_info else "未知"
        
        if not messagebox.askyesno(
            "确认删除",
            f"确定要删除此备份？\n\n"
            f"应用: {pkg_name}\n"
            f"路径: {backup_dir}\n\n"
            f"删除后无法恢复！"
        ):
            return
        
        self._adb_log(f"删除备份: {backup_dir}")
        
        try:
            success = self.backup_manager.delete_backup(backup_dir)
            if success:
                self._adb_log("备份已删除", "SUCCESS")
                self._refresh_backups()  # 刷新列表
            else:
                self._adb_log("删除失败", "ERROR")
        except Exception as e:
            self._adb_log(f"删除异常: {e}", "ERROR")

    def _cleanup_old_backups(self):
        """清理旧备份"""
        if not messagebox.askyesno("确认", "清理旧备份？"):
            return
        
        try:
            result = self.backup_manager.cleanup_old_backups(keep_count=5, keep_days=30)
            self._adb_log(f"清理完成: 删除 {result['deleted']} 个, 保留 {result['kept']} 个", "SUCCESS")
            self._refresh_backups()
        except Exception as e:
            self._adb_log(f"清理失败: {e}", "ERROR")

    def _tooltip(self, widget, text):
        def enter(event):
            self.status_var.set(text)
        def leave(event):
            self.status_var.set("就绪")
        widget.bind('<Enter>', enter)
        widget.bind('<Leave>', leave)

    def toggle_keystore(self):
        if self.auto_generate_key.get():
            self.keystore_path.set("")

    def _detect_apk_scheme_value(self, apk_path):
        """纯后台检测，返回 scheme、标志、显示文本和错误，不访问 Tk。"""
        self.log(f"[+] 检测 APK 签名方案: {apk_path}", "INFO")
        flags = {'v1': False, 'v2': True, 'v3': True, 'v4': False}
        cmd = self.tools.get_cmd('apksigner')
        if not cmd:
            return 'v2+v3+v4', flags, '未知', 'apksigner 不可用'
        try:
            result = subprocess.run(cmd + ['verify', '-v', str(apk_path)],
                                    capture_output=True, text=True)
        except Exception as exc:
            return 'v2+v3+v4', flags, '未知', str(exc)
        if result.returncode != 0:
            return 'v2+v3+v4', flags, '未知', result.stderr or result.stdout

        def verified(version):
            match = re.search(rf"Verified using {version} scheme[^:\n]*:\s*(true|false)",
                              result.stdout, re.I)
            return bool(match and match.group(1).lower() == 'true')

        flags = {version: verified(version) for version in ('v1', 'v2', 'v3', 'v4')}
        detected = [name for name in ('v1', 'v2', 'v3', 'v4') if flags[name]]
        scheme = '+'.join(detected) if detected else 'v2+v3+v4'
        sig_text = '+'.join(name.upper() for name in detected) if detected else '无签名'
        return scheme, flags, sig_text, None

    def detect_apk_scheme(self, apk_path):
        scheme, flags, sig_text, error = self._detect_apk_scheme_value(apk_path)
        self.detected_scheme.set(scheme)
        for version, enabled in flags.items():
            setattr(self, f'has_{version}', enabled)
        if error:
            self.log(f"  警告: 检测失败: {error}", "WARNING")
            self.scheme_label.config(text="检测到签名: 未知 (默认 v2+v3+v4)", foreground="orange")
        else:
            self.scheme_label.config(text=f"检测到签名: {sig_text} (使用: {scheme})", foreground="green")
            self.log(f"  OK 检测到签名方案: {sig_text}", "SUCCESS")

    def browse_apk(self):
        path = filedialog.askopenfilename(title="选择 APK 文件", filetypes=[("APK 文件", "*.apk"), ("所有文件", "*.*")])
        if path:
            self.apk_path.set(path)
            self.log(f"已选择 APK: {path}", "INFO")
            self.detect_apk_scheme(path)

    def browse_keystore(self):
        path = filedialog.askopenfilename(title="选择密钥库文件", filetypes=[("密钥库", "*.jks *.keystore *.p12"), ("所有文件", "*.*")])
        if path:
            self.keystore_path.set(path)
            self.auto_generate_key.set(False)
            self.log(f"已选择密钥库: {path}", "INFO")

    def log(self, message, level="INFO"):
        """输出日志到 ADB 日志区域（线程安全，如果 ADB 日志不可用则输出到控制台）"""
        try:
            timestamp = datetime.now().strftime("%H:%M:%S")
            # 优先写入 ADB 日志
            self.root.after(0, lambda: self._do_log_to_adb(timestamp, message, level))
        except Exception:
            print(f"[{level}] {message}")

    def _do_log_to_adb(self, timestamp, message, level):
        """将日志写入 ADB 日志区域"""
        try:
            if hasattr(self, 'adb_log_text') and self.adb_log_text:
                self.adb_log_text.insert(tk.END, f"[{timestamp}] [{level}] {message}\n", level)
                self.adb_log_text.see(tk.END)
        except Exception:
            pass

    def _show_error_dialog(self, title, message):
        """显示错误对话框（带防重复机制）"""
        if self._error_dialog_open:
            return
        self._error_dialog_open = True
        try:
            messagebox.showerror(title, message)
        finally:
            self._error_dialog_open = False

    def _show_info_dialog(self, title, message):
        """显示信息对话框（带防重复机制）"""
        if self._error_dialog_open:
            return
        self._error_dialog_open = True
        try:
            messagebox.showinfo(title, message)
        finally:
            self._error_dialog_open = False

    def _get_keystore(self, config=None):
        if config is None:
            config = self._snapshot_signing_config()
        if config['auto_generate']:
            timestamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
            keystore = self.work_dir / f"test_keystore_{timestamp}.jks"
            self._generate_keystore(keystore, config=config)
            return keystore
        else:
            keystore = Path(config['keystore_path'] or '')
            if not config['keystore_path'] or not keystore.exists():
                self.log("错误: 密钥库不存在", "ERROR")
                raise RuntimeError("密钥库不存在")
            return keystore

    def _full_process(self, apk, keystore=None, show_completion=True, scheme=None, config=None):
        self.log("="*50, "INFO")
        self.log("修改内容+签名流程", "INFO")
        self.log("="*50, "INFO")
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
        if keystore is None:
            keystore = self._get_keystore(config=config)

        # 复制原 APK
        temp_apk = self.work_dir / f"temp_{timestamp}.apk"
        shutil.copy2(apk, temp_apk)

        # 解压 → 清除旧签名 → 添加 test.txt → 重新打包
        # 避免 zipfile 'a' 模式破坏 V2 签名块位置
        temp_dir = self.work_dir / f"temp_dir_{timestamp}"
        self._unzip_apk(temp_apk, temp_dir)
        
        # 清除旧签名（META-INF）
        meta_dir = temp_dir / "META-INF"
        if meta_dir.exists():
            shutil.rmtree(meta_dir)
            self.log("  已清除旧签名 (META-INF)", "INFO")
        
        # 添加 test.txt
        assets_dir = temp_dir / "assets"
        assets_dir.mkdir(exist_ok=True)
        with open(assets_dir / "test.txt", 'w', encoding='utf-8') as f:
            f.write('MODIFIED BY APK_RESIGNER')
        self.log("  已添加 test.txt", "SUCCESS")
        self.log("    路径: assets/test.txt", "INFO")
        
        # 重新打包
        repacked = self.work_dir / f"repacked_{timestamp}.apk"
        self._rezip_apk(temp_dir, repacked)
        
        # 清理临时目录
        shutil.rmtree(temp_dir, ignore_errors=True)

        aligned = self.work_dir / f"aligned_{timestamp}.apk"
        self._zipalign(repacked, aligned)

        if scheme is None:
            scheme = self.detected_scheme.get()
        self._sign_with_scheme(aligned, keystore, scheme, config=config)

        # 输出到原 APK 同目录
        apk_path = Path(apk)
        final = apk_path.parent / f"{apk_path.stem}_resigned_{timestamp}.apk"
        shutil.copy2(aligned, final)
        idsig = Path(str(aligned) + '.idsig')
        if idsig.exists():
            shutil.copy2(idsig, Path(str(final) + '.idsig'))

        self.log(f"\n完成！", "SUCCESS")
        self.log(f"最终 APK: {final}", "SUCCESS")
        self.log(f"签名方案: {scheme}", "INFO")
        self.log(f"密钥库: {keystore}", "INFO")
        self._log_signature_details(final, scheme)
        self._compare_signatures(apk, final)
        if show_completion:
            self.root.after(0, lambda: self._show_info_dialog("完成", f"签名替换完成！\n\n最终 APK:\n{final}\n\n签名方案: {scheme}\n密钥库:\n{keystore}"))
        return str(final)

    def _generate_keystore(self, path, config=None):
        self.log(f"[+] 生成测试密钥库: {path.name}")
        path = Path(path)
        if config is None:
            config = self._snapshot_signing_config()
        path.parent.mkdir(parents=True, exist_ok=True)
        cmd = self.tools.get_cmd('keytool')
        if not cmd:
            self.log("错误: keytool 不可用", "ERROR")
            raise RuntimeError("keytool 不可用")
        self.log(f"  使用: {cmd[0]}", "INFO")
        cmd += [
            '-genkeypair', '-v',
            '-keystore', str(path),
            '-alias', config['alias'],
            '-keyalg', 'RSA',
            '-keysize', '2048',
            '-validity', '36500',
            '-dname', 'CN=Test, OU=Test, O=Test, L=Test, ST=Test, C=CN',
            '-storepass', config['password'],
            '-keypass', config['password']
        ]
        result = subprocess.run(cmd, capture_output=True, text=True)
        if result.returncode == 0 and path.exists():
            self.log(f"  OK 密钥库生成成功", "SUCCESS")
        else:
            self.log(f"  X 密钥库生成失败: rc={result.returncode}", "ERROR")
            if result.stderr:
                self.log(f"  stderr: {result.stderr}", "ERROR")
            if result.stdout:
                self.log(f"  stdout: {result.stdout}", "ERROR")
            # 显示完整命令，方便用户手动调试
            self.log(f"  命令: {' '.join(cmd[:5])} ...", "INFO")
            raise RuntimeError(f"密钥库生成失败: rc={result.returncode}")

    def _unzip_apk(self, apk, out_dir):
        self.log(f"[+] 解压 APK...")
        if out_dir.exists():
            shutil.rmtree(out_dir)
        out_dir.mkdir(parents=True, exist_ok=True)
        with zipfile.ZipFile(apk, 'r') as zf:
            zf.extractall(out_dir)
        self.log(f"  OK 解压完成", "SUCCESS")

    def _rezip_apk(self, source_dir, output_apk):
        self.log(f"[+] 重新打包 APK...")
        with zipfile.ZipFile(output_apk, 'w', zipfile.ZIP_DEFLATED) as zf:
            for root, dirs, files in os.walk(source_dir):
                for file in files:
                    file_path = Path(root) / file
                    arcname = str(file_path.relative_to(source_dir))
                    zf.write(file_path, arcname)
        self.log(f"  OK 打包完成", "SUCCESS")

    def _zipalign(self, input_apk, output_apk):
        self.log(f"[+] zipalign 对齐...")
        cmd = self.tools.get_cmd('zipalign')
        if not cmd:
            raise RuntimeError("zipalign 不可用")
        cmd += ['-p', '-f', '-v', '4', str(input_apk), str(output_apk)]
        result = subprocess.run(cmd, capture_output=True, text=True)
        if result.returncode == 0:
            self.log(f"  OK 对齐完成", "SUCCESS")
        else:
            raise RuntimeError(f"zipalign 失败: {result.stderr}")

    def _sign_with_scheme(self, apk_path, keystore, scheme="v2+v3+v4", config=None):
        """直接签名已对齐文件，避免二次重打包破坏 zipalign 或丢失签名结果。"""
        apk_path = Path(apk_path)
        if config is None:
            config = {'alias': self.alias.get(), 'password': self.password.get()}
        self.log(f"[+] 签名 APK: {apk_path}", "INFO")
        self.log(f"    签名方案: {scheme}", "INFO")
        cmd = self.tools.get_cmd('apksigner')
        if not cmd:
            raise RuntimeError("apksigner 不可用")
        enabled = set(scheme.split('+'))
        if not enabled or enabled == {'v4'}:
            enabled.update({'v2', 'v3'})
        base_cmd = [
            'sign', '--ks', str(keystore), '--ks-key-alias', config['alias'],
            '--ks-pass', f"pass:{config['password']}", '--key-pass', f"pass:{config['password']}",
            '--min-sdk-version', '21',
            '--v1-signing-enabled', str('v1' in enabled).lower(),
            '--v2-signing-enabled', str('v2' in enabled).lower(),
            '--v3-signing-enabled', str('v3' in enabled).lower(),
            '--v4-signing-enabled', str('v4' in enabled).lower(),
            str(apk_path)
        ]
        result = subprocess.run(cmd + base_cmd, capture_output=True, text=True)
        if result.returncode != 0:
            self.log(f"  签名失败: {result.stderr}", "ERROR")
            raise RuntimeError(f"签名失败: {result.stderr or result.stdout}")
        self.log("  签名完成", "SUCCESS")

    def _log_signature_details(self, apk, scheme):
        """记录签名详情：V1 位置、V2/V3/V4 摘要信息"""
        self.log(f"\n[+] 签名详情分析:", "INFO")
        
        enabled = set(scheme.split('+'))
        # V1 签名详情：列出 META-INF/ 下所有文件
        if 'v1' in enabled:
            self.log(f"  V1 签名 (JAR) 位置:", "INFO")
            with zipfile.ZipFile(apk, 'r') as zf:
                meta_files = [f for f in zf.namelist() if f.startswith('META-INF/')]
                if meta_files:
                    for f in meta_files:
                        info = zf.getinfo(f)
                        self.log(f"    {f} ({info.file_size} bytes)", "INFO")
                else:
                    self.log(f"    META-INF/ 为空（V1 签名未生成）", "WARNING")
        
        # V2/V3/V4 签名详情：用 apksigner 验证并提取关键信息
        if enabled.intersection({'v2', 'v3', 'v4'}):
            self.log(f"  V2/V3/V4 签名 (APK Signing Block):", "INFO")
            cmd = self.tools.get_cmd('apksigner')
            if cmd:
                cmd += ['verify', '-v', str(apk)]
                result = subprocess.run(cmd, capture_output=True, text=True)
                if result.returncode == 0:
                    for line in result.stdout.strip().split('\n'):
                        if 'Verified using' in line or 'Number of signers' in line:
                            self.log(f"    {line}", "INFO")
                else:
                    self.log(f"    验证输出: {result.stderr}", "WARNING")
            
            try:
                with zipfile.ZipFile(apk) as zf:
                    damaged = zf.testzip()
                self.log("    APK ZIP 结构正常" if not damaged else f"    ZIP 损坏条目: {damaged}",
                         "INFO" if not damaged else "WARNING")
            except Exception as exc:
                self.log(f"    APK 结构校验失败: {exc}", "WARNING")

    def _compare_signatures(self, original, modified):
        self.log(f"\n[+] 签名对比:", "INFO")
        for label, path in [("原始", original), ("修改", modified)]:
            with open(path, 'rb') as f:
                md5 = hashlib.md5(f.read()).hexdigest()
            self.log(f"  {label}: {md5}", "INFO")
        self.log(f"\n警告: 签名已替换，完整性校验应当失败！", "WARNING")

    def show_help(self):
        help_text = """APK 签名替换工具 - 使用说明

ADB 模块：
设备连接 - 连接安卓设备，查看设备信息
应用列表 - 扫描车机应用，一键导出+签名
备份还原 - 创建备份，随时还原
ADB日志 - 查看操作日志和签名结果

测试方法：
1. 连接设备 → 扫描应用 → 选择应用
2. 一键处理：导出 → 备份 → 签名 → 安装测试
3. 预期结果：系统拒绝安装（签名不匹配）

签名方案：V1(5.0-6.0) / V2(7.0+) / V3(9.0+) / V4(11.0+)
工具自动检测原方案并保持，无需手动选择。

注意：签名后的APK无法安装是预期行为，用于测试校验机制。
        """
        messagebox.showinfo("使用说明", help_text)

    # ═══════════════════════════════════════════════════
    # 证书扫描页 UI
    # ═══════════════════════════════════════════════════

    def _build_apk_cert_scanner_ui(self, parent):
        """构建APK证书扫描子页签"""
        parent.columnconfigure(0, weight=1)
        parent.rowconfigure(2, weight=1)
        
        # 初始化证书扫描器
        self.cert_scanner = None
        self.apk_cert_results = []  # APK证书扫描结果列表
        self.selected_apk_certs = []  # 选中的APK（用于对比）
        
        if CERT_SCANNER_AVAILABLE and CERT_CRYPTO_AVAILABLE:
            self.cert_scanner = CertScanner(str(self.work_dir / "cert_scan"))
        
        # ── 工具栏 ──
        toolbar = ttk.Frame(parent)
        toolbar.grid(row=0, column=0, sticky=(tk.W, tk.E), pady=5)
        
        ttk.Button(toolbar, text="选择APK", command=self._cert_select_apk, width=12).pack(side=tk.LEFT, padx=2)
        ttk.Button(toolbar, text="选择文件夹", command=self._cert_select_folder, width=13).pack(side=tk.LEFT, padx=2)
        ttk.Button(toolbar, text="刷新列表", command=self._cert_refresh_apk_list, width=10).pack(side=tk.LEFT, padx=2)
        ttk.Button(toolbar, text="清空", command=self._cert_clear_apk, width=10).pack(side=tk.LEFT, padx=2)
        ttk.Separator(toolbar, orient=tk.VERTICAL).pack(side=tk.LEFT, padx=10, fill=tk.Y)
        ttk.Button(toolbar, text="导出CSV", command=self._cert_export_csv, width=12).pack(side=tk.LEFT, padx=2)
        ttk.Button(toolbar, text="导出TXT", command=self._cert_export_txt, width=12).pack(side=tk.LEFT, padx=2)
        ttk.Button(toolbar, text="对比选中", command=self._cert_compare_apk, width=12).pack(side=tk.LEFT, padx=10)
        
        # 依赖状态提示
        if not self.cert_scanner:
            ttk.Label(toolbar, text="警告: 证书解析组件初始化失败，请点击扫描查看详细错误", foreground="red").pack(side=tk.RIGHT, padx=5)
        
        # ── 搜索栏 ──
        search_frame = ttk.Frame(parent)
        search_frame.grid(row=1, column=0, sticky=(tk.W, tk.E), pady=2)
        ttk.Label(search_frame, text="搜索:").pack(side=tk.LEFT, padx=5)
        self.cert_apk_search_var = tk.StringVar()
        self.cert_apk_search_var.trace_add("write", lambda *args: self._cert_filter_apk_list())
        ttk.Entry(search_frame, textvariable=self.cert_apk_search_var, width=30).pack(side=tk.LEFT, padx=5)
        ttk.Label(search_frame, text="提示: 选中两个APK后点击对比").pack(side=tk.RIGHT, padx=10)
        
        # ── 左右分栏 ──
        paned = ttk.PanedWindow(parent, orient=tk.HORIZONTAL)
        paned.grid(row=2, column=0, sticky=(tk.W, tk.E, tk.N, tk.S), pady=5)
        
        # 左侧: 证书列表
        left_frame = ttk.LabelFrame(paned, text="APK证书列表", padding="5")
        paned.add(left_frame, weight=2)
        left_frame.columnconfigure(0, weight=1)
        left_frame.rowconfigure(0, weight=1)
        
        columns = ('select', 'apk_name', 'scheme', 'sha1', 'status', 'valid_until')
        self.apk_cert_tree = ttk.Treeview(left_frame, columns=columns, show='headings', height=12)
        self.apk_cert_tree.heading('select', text='选择')
        self.apk_cert_tree.heading('apk_name', text='APK文件名')
        self.apk_cert_tree.heading('scheme', text='签名方案')
        self.apk_cert_tree.heading('sha1', text='SHA1(前16位)')
        self.apk_cert_tree.heading('status', text='状态')
        self.apk_cert_tree.heading('valid_until', text='有效期至')
        self.apk_cert_tree.column('select', width=40, anchor='center')
        self.apk_cert_tree.column('apk_name', width=180)
        self.apk_cert_tree.column('scheme', width=80)
        self.apk_cert_tree.column('sha1', width=130)
        self.apk_cert_tree.column('status', width=80)
        self.apk_cert_tree.column('valid_until', width=100)
        self.apk_cert_tree.grid(row=0, column=0, sticky=(tk.W, tk.E, tk.N, tk.S))
        self.apk_cert_tree.bind("<<TreeviewSelect>>", self._cert_on_apk_select)
        
        # 绑定复选框点击
        self.apk_cert_tree.bind("<Button-1>", self._cert_on_apk_tree_click)
        
        vsb = ttk.Scrollbar(left_frame, orient="vertical", command=self.apk_cert_tree.yview)
        vsb.grid(row=0, column=1, sticky=(tk.N, tk.S))
        self.apk_cert_tree.configure(yscrollcommand=vsb.set)
        
        # 右侧: 证书详情
        right_frame = ttk.LabelFrame(paned, text="证书详情", padding="10")
        paned.add(right_frame, weight=3)
        right_frame.columnconfigure(0, weight=1)
        right_frame.rowconfigure(0, weight=1)
        
        self.cert_detail_text = scrolledtext.ScrolledText(right_frame, wrap=tk.WORD, font=("Consolas", 9), height=20)
        self.cert_detail_text.grid(row=0, column=0, sticky=(tk.W, tk.E, tk.N, tk.S))
        self.cert_detail_text.insert(tk.END, "请扫描APK文件查看证书详情\n")
        self.cert_detail_text.config(state="disabled")
        
        # 底部统计栏
        self.cert_apk_status = tk.StringVar(value="就绪 | 已扫描: 0")
        status_bar = ttk.Label(parent, textvariable=self.cert_apk_status, relief=tk.SUNKEN)
        status_bar.grid(row=3, column=0, sticky=(tk.W, tk.E), pady=5)

    def _build_device_cert_scanner_ui(self, parent):
        """构建车机根证书扫描子页签"""
        parent.columnconfigure(0, weight=1)
        parent.rowconfigure(4, weight=1)
        
        self.root_cert_results = []  # 根证书扫描结果
        self.root_cert_selected = set()  # 已勾选证书的原始结果索引
        self.root_device_var = tk.StringVar()
        self.root_device_display_map = {}
        self.root_device_info_map = {}
        self._root_adb_connecting = False
        self._root_scan_after_connect = False
        
        # ── 工具栏 ──
        toolbar = ttk.Frame(parent)
        toolbar.grid(row=0, column=0, sticky=(tk.W, tk.E), pady=5)
        
        self.root_device_status_label = ttk.Label(toolbar, text="设备状态: 未连接", font=("Microsoft YaHei", 10, "bold"), foreground="red")
        self.root_device_status_label.pack(side=tk.LEFT, padx=5)
        
        ttk.Separator(toolbar, orient=tk.VERTICAL).pack(side=tk.LEFT, padx=8, fill=tk.Y)
        self.root_auto_adb_button = ttk.Button(
            toolbar, text="自动连接ADB", command=self._cert_auto_connect_adb, width=14,
        )
        self.root_auto_adb_button.pack(side=tk.LEFT, padx=2)
        self.root_device_combo = ttk.Combobox(
            toolbar, textvariable=self.root_device_var, state="readonly", width=30,
        )
        self.root_device_combo.pack(side=tk.LEFT, padx=4)
        self.root_device_combo.bind(
            "<<ComboboxSelected>>", self._cert_on_root_device_selected,
        )
        ttk.Separator(toolbar, orient=tk.VERTICAL).pack(side=tk.LEFT, padx=8, fill=tk.Y)
        
        ttk.Button(toolbar, text="扫描根证书", command=self._cert_scan_root_certs, width=12).pack(side=tk.LEFT, padx=2)
        ttk.Button(toolbar, text="刷新", command=self._cert_refresh_root_certs, width=10).pack(side=tk.LEFT, padx=2)
        ttk.Separator(toolbar, orient=tk.VERTICAL).pack(side=tk.LEFT, padx=10, fill=tk.Y)
        ttk.Button(toolbar, text="导出CSV", command=self._cert_export_root_csv, width=12).pack(side=tk.LEFT, padx=2)
        ttk.Button(toolbar, text="导出TXT", command=self._cert_export_root_txt, width=12).pack(side=tk.LEFT, padx=2)
        ttk.Button(toolbar, text="导出证书文件", command=self._cert_export_selected_root_files, width=14).pack(side=tk.LEFT, padx=2)
        
        # 依赖状态提示
        if not CERT_CRYPTO_AVAILABLE:
            ttk.Label(toolbar, text="警告: 证书解析组件初始化失败，请点击扫描查看详细错误", foreground="red").pack(side=tk.RIGHT, padx=5)
        
        # ── 路径提示 ──
        path_frame = ttk.Frame(parent)
        path_frame.grid(row=1, column=0, sticky=(tk.W, tk.E), pady=2)
        ttk.Label(path_frame, text="扫描方式:", foreground="gray").pack(side=tk.LEFT, padx=5)
        ttk.Label(path_frame, text="从 /system /vendor /data/misc/keychain /etc 递归搜索 .0/.pem/.crt", foreground="blue").pack(side=tk.LEFT, padx=5)
        
        # ── 筛选栏 ──
        filter_frame = ttk.Frame(parent)
        filter_frame.grid(row=2, column=0, sticky=(tk.W, tk.E), pady=2)
        
        ttk.Label(filter_frame, text="筛选:").pack(side=tk.LEFT, padx=5)
        self.root_filter_var = tk.StringVar(value="全部")
        filter_combo = ttk.Combobox(filter_frame, textvariable=self.root_filter_var, 
                                    values=["全部", "即将过期", "已过期"], 
                                    state="readonly", width=12)
        filter_combo.pack(side=tk.LEFT, padx=2)
        self.root_filter_var.trace_add("write", lambda *args: self._cert_refresh_root_tree())
        
        ttk.Label(filter_frame, text="搜索:").pack(side=tk.LEFT, padx=(20, 5))
        self.root_search_var = tk.StringVar()
        self.root_search_var.trace_add("write", lambda *args: self._cert_refresh_root_tree())
        ttk.Entry(filter_frame, textvariable=self.root_search_var, width=30).pack(side=tk.LEFT, padx=5)
        
        # ── 统计栏 ──
        self.root_cert_stats = tk.StringVar(value="总计: 0 | 警告:即将过期: 0 | 错误:已过期: 0 | 已连接正常: 0")
        stats_label = ttk.Label(parent, textvariable=self.root_cert_stats, font=("Microsoft YaHei", 9))
        stats_label.grid(row=3, column=0, sticky=(tk.W, tk.E), pady=2)
        
        # ── 左右分栏 ──
        paned = ttk.PanedWindow(parent, orient=tk.HORIZONTAL)
        paned.grid(row=4, column=0, sticky=(tk.W, tk.E, tk.N, tk.S), pady=5)
        
        # 左侧: 根证书列表
        left_frame = ttk.LabelFrame(paned, text="系统根证书列表", padding="5")
        paned.add(left_frame, weight=2)
        left_frame.columnconfigure(0, weight=1)
        left_frame.rowconfigure(0, weight=1)
        
        columns = ('select', 'filename', 'subject', 'issuer', 'sha1', 'status', 'valid_until')
        self.root_cert_tree = ttk.Treeview(left_frame, columns=columns, show='headings', height=12)
        self.root_cert_tree.heading('select', text='[ ] 全选', command=self._cert_toggle_all_root)
        self.root_cert_tree.heading('filename', text='文件名')
        self.root_cert_tree.heading('subject', text='证书主题')
        self.root_cert_tree.heading('issuer', text='颁发者')
        self.root_cert_tree.heading('sha1', text='SHA1(前16位)')
        self.root_cert_tree.heading('status', text='状态')
        self.root_cert_tree.heading('valid_until', text='有效期至')
        self.root_cert_tree.column('select', width=65, anchor='center', stretch=False)
        self.root_cert_tree.column('filename', width=100)
        self.root_cert_tree.column('subject', width=150)
        self.root_cert_tree.column('issuer', width=150)
        self.root_cert_tree.column('sha1', width=130)
        self.root_cert_tree.column('status', width=60)
        self.root_cert_tree.column('valid_until', width=100)
        self.root_cert_tree.grid(row=0, column=0, sticky=(tk.W, tk.E, tk.N, tk.S))
        self.root_cert_tree.bind("<<TreeviewSelect>>", self._cert_on_root_select)
        self.root_cert_tree.bind("<Button-1>", self._cert_on_root_tree_click)
        
        vsb = ttk.Scrollbar(left_frame, orient="vertical", command=self.root_cert_tree.yview)
        vsb.grid(row=0, column=1, sticky=(tk.N, tk.S))
        self.root_cert_tree.configure(yscrollcommand=vsb.set)
        
        # 右侧: 证书详情
        right_frame = ttk.LabelFrame(paned, text="证书详情", padding="10")
        paned.add(right_frame, weight=3)
        right_frame.columnconfigure(0, weight=1)
        right_frame.rowconfigure(0, weight=1)
        
        self.root_cert_detail = scrolledtext.ScrolledText(right_frame, wrap=tk.WORD, font=("Consolas", 9), height=20)
        self.root_cert_detail.grid(row=0, column=0, sticky=(tk.W, tk.E, tk.N, tk.S))
        self.root_cert_detail.insert(tk.END, "连接ADB设备后点击「扫描根证书」查看系统CA证书详情\n")
        self.root_cert_detail.config(state="disabled")
        
        # 底部状态栏
        self.root_cert_status = tk.StringVar(value="就绪 | 请先连接ADB设备")
        status_bar = ttk.Label(parent, textvariable=self.root_cert_status, relief=tk.SUNKEN)
        status_bar.grid(row=5, column=0, sticky=(tk.W, tk.E), pady=5)

    # ═══════════════════════════════════════════════════
    # APK证书扫描 - 事件处理
    # ═══════════════════════════════════════════════════

    def _cert_select_apk(self):
        """选择APK文件"""
        paths = filedialog.askopenfilenames(
            title="选择APK文件",
            filetypes=[("APK 文件", "*.apk"), ("所有文件", "*.*")]
        )
        if paths:
            self._cert_scan_apk_files(list(paths))

    def _cert_select_folder(self):
        """选择文件夹并在后台批量扫描。"""
        path = filedialog.askdirectory(title="选择包含APK的文件夹")
        if path and self.cert_scanner:
            paths = [str(item) for item in Path(path).rglob('*.apk')]
            self._cert_scan_apk_files(paths)

    def _cert_scan_apk_files(self, paths):
        """后台扫描 APK，结果在主线程一次性刷新。"""
        if not self.cert_scanner:
            messagebox.showwarning("提示", _cert_crypto_error_message())
            return
        if getattr(self, '_apk_cert_scanning', False):
            messagebox.showinfo("提示", "已有证书扫描任务正在执行")
            return
        if not paths:
            messagebox.showinfo("提示", "所选目录没有 APK 文件")
            return
        self._apk_cert_scanning = True
        self.cert_apk_status.set(f"正在扫描 {len(paths)} 个APK...")
        threading.Thread(target=self._do_cert_scan_apk_files, args=(list(paths),), daemon=True).start()

    def _do_cert_scan_apk_files(self, paths):
        try:
            existing = {str(Path(item.apk_path).resolve()) for item in self.apk_cert_results}
            results = []
            for path in paths:
                resolved = str(Path(path).resolve())
                if resolved in existing:
                    continue
                results.append(self.cert_scanner.scan_apk(path))
                existing.add(resolved)
            self.root.after(0, lambda: self._apply_apk_cert_results(results, extend=True))
        except Exception as exc:
            self.root.after(0, lambda msg=str(exc): messagebox.showerror("扫描失败", msg))
        finally:
            self._apk_cert_scanning = False

    def _apply_apk_cert_results(self, results, extend=True):
        if extend:
            self.apk_cert_results.extend(results)
        else:
            self.apk_cert_results = results
        self._cert_refresh_apk_tree()
        errors = sum(1 for item in self.apk_cert_results if item.error)
        self.cert_apk_status.set(f"扫描完成 | 已扫描: {len(self.apk_cert_results)} | 异常: {errors}")

    def _cert_refresh_apk_tree(self):
        """刷新APK证书列表显示"""
        self.apk_cert_tree.delete(*self.apk_cert_tree.get_children())
        
        keyword = self.cert_apk_search_var.get().lower()
        
        for i, info in enumerate(self.apk_cert_results):
            if keyword and keyword not in info.apk_name.lower():
                continue
            
            cert = info.primary_cert
            if cert:
                values = (
                    "[ ]",  # 复选框
                    info.apk_name,
                    info.signing_scheme,
                    cert.sha1[:19] if len(cert.sha1) > 19 else cert.sha1,  # 前16位+冒号
                    cert.status_text,
                    cert.not_after.strftime("%Y-%m-%d") if cert.not_after else "N/A"
                )
                tags = ("expired",) if cert.is_expired else ("expiring_soon",) if cert.is_expiring_soon else ("normal",)
            else:
                values = ("[ ]", info.apk_name, info.signing_scheme, "N/A", "无证书", "N/A")
                tags = ("no_cert",)
            
            self.apk_cert_tree.insert('', tk.END, values=values, tags=tags, iid=str(i))
        
        # 设置标签颜色
        self.apk_cert_tree.tag_configure("expired", foreground="red")
        self.apk_cert_tree.tag_configure("expiring_soon", foreground="orange")
        self.apk_cert_tree.tag_configure("normal", foreground="green")
        self.apk_cert_tree.tag_configure("no_cert", foreground="gray")

    def _cert_filter_apk_list(self):
        """过滤APK列表"""
        self._cert_refresh_apk_tree()

    def _cert_on_apk_tree_click(self, event):
        """处理APK列表点击事件（复选框）"""
        region = self.apk_cert_tree.identify_region(event.x, event.y)
        if region == "cell":
            column = self.apk_cert_tree.identify_column(event.x)
            if column == "#1":  # 第一列是选择列
                item = self.apk_cert_tree.identify_row(event.y)
                if item:
                    values = list(self.apk_cert_tree.item(item, 'values'))
                    values[0] = "[X]" if values[0] == "[ ]" else "[ ]"
                    self.apk_cert_tree.item(item, values=tuple(values))

    def _cert_on_apk_select(self, event):
        """选中APK显示详情"""
        selection = self.apk_cert_tree.selection()
        if not selection:
            return
        
        idx = int(selection[0])
        if idx >= len(self.apk_cert_results):
            return
        
        info = self.apk_cert_results[idx]
        self._cert_show_apk_detail(info)

    def _cert_show_apk_detail(self, info):
        """显示APK证书详情"""
        self.cert_detail_text.config(state="normal")
        self.cert_detail_text.delete(1.0, tk.END)
        
        text = f"APK文件: {info.apk_name}\n"
        text += f"路径 路径: {info.apk_path}\n"
        text += f"签名 签名方案: {info.signing_scheme}\n"
        text += f"证书数量: {info.cert_count}\n\n"
        
        if info.error:
            text += f"警告: 错误: {info.error}\n"
        
        for cert in info.certificates:
            text += f"{'─' * 50}\n"
            text += f"[证书 #{cert.index}]\n"
            text += f"  SHA1:    {cert.sha1}\n"
            text += f"  SHA256:  {cert.sha256}\n"
            text += f"  MD5:     {cert.md5}\n"
            text += f"  颁发者:  {cert.issuer}\n"
            text += f"  主题:    {cert.subject}\n"
            text += f"  序列号:  {cert.serial_number}\n"
            text += f"  有效期:  {cert.not_before.strftime('%Y-%m-%d') if cert.not_before else '?'} ~ {cert.not_after.strftime('%Y-%m-%d') if cert.not_after else '?'}\n"
            text += f"  状态:    {cert.status_text} {cert.status_icon}\n"
            text += f"  公钥算法: {cert.public_key_algorithm}\n"
            text += f"  签名算法: {cert.signature_algorithm}\n\n"
        
        self.cert_detail_text.insert(tk.END, text)
        self.cert_detail_text.config(state="disabled")

    def _cert_compare_apk(self):
        """对比两个选中的APK证书"""
        selected = []
        for item in self.apk_cert_tree.get_children():
            values = self.apk_cert_tree.item(item, 'values')
            if values and values[0] == "[X]":
                selected.append(int(item))
        
        if len(selected) != 2:
            messagebox.showwarning("提示", "请选中两个APK进行对比\n(点击第一列的复选框)")
            return
        
        info1 = self.apk_cert_results[selected[0]]
        info2 = self.apk_cert_results[selected[1]]
        
        result = self.cert_scanner.compare_apks(info1, info2)
        
        detail_text = "\n".join(result["details"])
        if result["same_signature"]:
            messagebox.showinfo("对比结果", f"已连接 两个APK证书完全相同\n\n{detail_text}")
        else:
            messagebox.showinfo("对比结果", f"错误: 两个APK证书不同\n\n{detail_text}")

    def _cert_refresh_apk_list(self):
        """后台重新扫描当前列表。"""
        if not self.apk_cert_results:
            messagebox.showinfo("提示", "列表为空，请先选择APK文件")
            return
        paths = [info.apk_path for info in self.apk_cert_results if Path(info.apk_path).exists()]
        if getattr(self, '_apk_cert_scanning', False):
            return
        self._apk_cert_scanning = True
        self.cert_apk_status.set("正在重新扫描...")
        def worker():
            try:
                results = [self.cert_scanner.scan_apk(path) for path in paths]
                self.root.after(0, lambda: self._apply_apk_cert_results(results, extend=False))
            except Exception as exc:
                self.root.after(0, lambda msg=str(exc): messagebox.showerror("刷新失败", msg))
            finally:
                self._apk_cert_scanning = False
        threading.Thread(target=worker, daemon=True).start()

    def _cert_clear_apk(self):
        """清空APK列表"""
        self.apk_cert_results = []
        self.apk_cert_tree.delete(*self.apk_cert_tree.get_children())
        self.cert_detail_text.config(state="normal")
        self.cert_detail_text.delete(1.0, tk.END)
        self.cert_detail_text.config(state="disabled")
        self.cert_apk_status.set("已清空 | 已扫描: 0")

    def _cert_export_csv(self):
        """导出APK证书CSV"""
        if not self.apk_cert_results:
            messagebox.showwarning("提示", "列表为空")
            return
        path = filedialog.asksaveasfilename(
            title="导出CSV",
            defaultextension=".csv",
            filetypes=[("CSV 文件", "*.csv")]
        )
        if path and self.cert_scanner:
            self.cert_scanner.export_to_csv(self.apk_cert_results, path)
            messagebox.showinfo("导出成功", f"已导出到:\n{path}")

    def _cert_export_txt(self):
        """导出APK证书TXT"""
        if not self.apk_cert_results:
            messagebox.showwarning("提示", "列表为空")
            return
        path = filedialog.asksaveasfilename(
            title="导出TXT",
            defaultextension=".txt",
            filetypes=[("文本文件", "*.txt")]
        )
        if path and self.cert_scanner:
            self.cert_scanner.export_to_txt(self.apk_cert_results, path)
            messagebox.showinfo("导出成功", f"已导出到:\n{path}")

    # ═══════════════════════════════════════════════════
    # 车机根证书扫描 - 事件处理
    # ═══════════════════════════════════════════════════

    def _cert_scan_root_certs(self):
        """扫描设备根证书；未选择设备时先在本页自动连接。"""
        if not CERT_SCANNER_AVAILABLE or not CERT_CRYPTO_AVAILABLE:
            messagebox.showwarning("提示", _cert_crypto_error_message())
            return
        if getattr(self, '_root_cert_scanning', False):
            return
        if not self._get_shared_adb_serial():
            self._cert_auto_connect_adb(scan_after=True)
            return
        self._start_root_cert_scan()

    def _start_root_cert_scan(self):
        """使用两个页面共享的当前设备启动后台扫描。"""
        if getattr(self, '_root_cert_scanning', False):
            return
        if not self._get_shared_adb_serial():
            self._cert_auto_connect_adb(scan_after=True)
            return
        self._root_cert_scanning = True
        self._cert_update_root_device_status()
        self.root_cert_status.set("正在扫描设备根证书...")
        thread = threading.Thread(target=self._cert_do_scan_root_certs)
        thread.daemon = True
        thread.start()

    def _cert_auto_connect_adb(self, scan_after=False):
        """在根证书页自动发现并选择设备，可连接成功后继续扫描。"""
        if not self.adb_manager:
            messagebox.showwarning("提示", "ADB 模块未加载，无法自动连接")
            return
        if getattr(self, '_root_cert_scanning', False):
            messagebox.showinfo("提示", "根证书正在扫描，请等待完成后再切换设备")
            return
        if self._root_adb_connecting:
            self._root_scan_after_connect = self._root_scan_after_connect or scan_after
            return

        self._root_adb_connecting = True
        self._root_scan_after_connect = scan_after
        self.root_auto_adb_button.config(state="disabled")
        self.root_cert_status.set("正在自动发现并连接 ADB 设备...")
        current_serial = self._get_shared_adb_serial()

        def worker():
            devices = []
            try:
                devices = self.adb_manager.list_devices()
                ready = [dev for dev in devices if dev.is_ready]
                selected = next(
                    (dev for dev in ready if dev.serial == current_serial), None,
                )
                if selected is None and ready:
                    selected = ready[0]
                if selected is None:
                    if devices:
                        states = "；".join(
                            f"{dev.serial}({dev.state})" for dev in devices
                        )
                        detail = f"检测到设备，但均不可用：{states}"
                    else:
                        detail = "未检测到 ADB 设备，请检查 USB／网络连接和设备授权"
                    raise RuntimeError(detail)

                serial = str(selected.serial)
                self.adb_manager.selected_device = serial
                try:
                    info = self.adb_manager.get_device_info()
                except Exception:
                    info = {}
                self.root.after(0, lambda: self._cert_finish_adb_connect(
                    devices=devices, serial=serial, info=info,
                ))
            except Exception as exc:
                message = str(exc)
                self.root.after(0, lambda: self._cert_finish_adb_connect(
                    devices=devices, error=message,
                ))

        threading.Thread(target=worker, daemon=True).start()

    def _cert_finish_adb_connect(self, devices=None, serial='', info=None, error=''):
        """主线程同步两个页面；自动连接触发的扫描在此继续。"""
        self._root_adb_connecting = False
        self.root_auto_adb_button.config(state="normal")
        devices = list(devices or [])
        start_scan = self._root_scan_after_connect
        self._root_scan_after_connect = False

        if error:
            # 自动发现失败时清除可能已经离线／失效的旧选择，避免跨页误显示。
            self._disconnect_device()
            if devices:
                self._populate_devices(devices)
            self._cert_update_root_device_status()
            self.root_cert_status.set(f"ADB 自动连接失败: {error}")
            messagebox.showwarning("ADB 自动连接失败", error)
            return

        self.selected_device = str(serial)
        self.adb_manager.selected_device = str(serial)
        self._populate_devices(devices, {} if info is None else info)
        self._cert_update_root_device_status()
        self.root_cert_status.set(f"ADB 已连接: {serial}")
        if start_scan:
            self._start_root_cert_scan()

    def _cert_populate_root_devices(self, devices):
        """同步根证书页设备下拉框，保留两个页面共同选择的设备。"""
        if not hasattr(self, 'root_device_combo'):
            return
        displays = []
        self.root_device_display_map = {}
        self.root_device_info_map = {}
        state_texts = {
            'device': '可用', 'unauthorized': '未授权', 'offline': '离线',
        }
        for dev in devices:
            state_text = state_texts.get(dev.state, dev.state)
            display = f"{dev.serial} | {dev.model or '未知型号'} | {state_text}"
            displays.append(display)
            self.root_device_display_map[display] = str(dev.serial)
            self.root_device_info_map[str(dev.serial)] = dev
        self.root_device_combo.config(values=displays)

        selected = self._get_shared_adb_serial()
        selected_display = next(
            (text for text, serial in self.root_device_display_map.items()
             if serial == selected), '',
        )
        self.root_device_var.set(selected_display)

    def _cert_on_root_device_selected(self, _event=None):
        """根证书页直接切换设备，APK 签名工具页同步使用同一设备。"""
        if self._root_adb_connecting or getattr(self, '_root_cert_scanning', False):
            self._cert_update_root_device_status()
            return
        display = self.root_device_var.get()
        serial = self.root_device_display_map.get(display)
        if not serial or serial == self._get_shared_adb_serial():
            return
        dev = self.root_device_info_map.get(serial)
        if not dev or not dev.is_ready:
            messagebox.showwarning("提示", f"设备 {serial} 当前不可用，请检查授权或连接状态")
            self._cert_update_root_device_status()
            return

        self.selected_device = serial
        self.adb_manager.selected_device = serial
        self._update_device_ui_connected(serial, {})
        for item_id in self.device_tree.get_children():
            if self.device_tree.item(item_id, 'values')[0] == serial:
                self.device_tree.selection_set(item_id)
                self.device_tree.see(item_id)
                break
        self.root_cert_status.set(f"ADB 已切换: {serial}")

    def _cert_do_scan_root_certs(self):
        """后台扫描设备根证书"""
        try:
            from cert_scanner import RootCertScanner
            scanner = RootCertScanner(self.adb_manager, str(self.work_dir / 'root_cert_scan'))
            
            results = scanner.list_root_certs()
            errors = list(scanner.last_errors)
            self.root_cert_selected.clear()
            self.root_cert_results = results
            
            self.root.after(0, self._cert_refresh_root_tree)
            summary = f"扫描完成 | 共 {len(results)} 个根证书"
            if errors:
                summary += f" | 警告 {len(errors)} 项"
            self.root.after(0, lambda text=summary: self.root_cert_status.set(text))
            if not results and errors:
                detail = "\n".join(errors[:5])
                self.root.after(0, lambda text=detail: messagebox.showwarning(
                    "未解析到证书", f"扫描过程中有文件提取或解析失败：\n\n{text}"))
            
        except Exception as e:
            self.root.after(0, lambda msg=str(e): self.root_cert_status.set(f"扫描失败: {msg}"))
            self.root.after(0, lambda msg=str(e): messagebox.showerror("错误", f"扫描失败: {msg}"))
        finally:
            self._root_cert_scanning = False

    def _cert_refresh_root_certs(self):
        """刷新根证书列表；无设备时同样支持本页自动连接。"""
        self._cert_update_root_device_status()
        self._cert_scan_root_certs()

    def _cert_refresh_root_tree(self):
        """刷新根证书列表显示"""
        self.root_cert_tree.delete(*self.root_cert_tree.get_children())
        
        keyword = self.root_search_var.get().lower()
        filter_type = self.root_filter_var.get()
        
        total = 0
        expired = 0
        expiring = 0
        normal = 0
        
        for i, cert in enumerate(self.root_cert_results):
            total += 1
            
            # 统计状态
            if cert.is_expired:
                expired += 1
            elif cert.is_expiring_soon:
                expiring += 1
            else:
                normal += 1
            
            # 筛选
            if filter_type == "已过期" and not cert.is_expired:
                continue
            if filter_type == "即将过期" and not cert.is_expiring_soon:
                continue
            
            # 关键词搜索
            if keyword and keyword not in cert.subject.lower() and keyword not in cert.issuer.lower() and keyword not in cert.sha1.lower():
                continue
            
            # 显示
            filename = cert.filename if cert.filename else f"{cert.sha1[:8].replace(':', '')}.0"
            
            values = (
                "[X]" if i in self.root_cert_selected else "[ ]",
                filename,
                cert.subject[:30] + "..." if len(cert.subject) > 30 else cert.subject,
                cert.issuer[:30] + "..." if len(cert.issuer) > 30 else cert.issuer,
                cert.sha1[:19] if len(cert.sha1) > 19 else cert.sha1,
                cert.status_text,
                cert.not_after.strftime("%Y-%m-%d") if cert.not_after else "N/A"
            )
            tags = ("expired",) if cert.is_expired else ("expiring_soon",) if cert.is_expiring_soon else ("normal",)
            
            self.root_cert_tree.insert('', tk.END, values=values, tags=tags, iid=str(i))
        
        # 颜色标签
        self.root_cert_tree.tag_configure("expired", foreground="red")
        self.root_cert_tree.tag_configure("expiring_soon", foreground="orange")
        self.root_cert_tree.tag_configure("normal", foreground="green")
        
        self._cert_update_root_stats()
        self._cert_update_root_selection_ui()

    def _cert_update_root_stats(self):
        """同步根证书状态和勾选数量。"""
        total_all = len(self.root_cert_results)
        expired_all = sum(1 for c in self.root_cert_results if c.is_expired)
        expiring_all = sum(1 for c in self.root_cert_results if c.is_expiring_soon and not c.is_expired)
        normal_all = total_all - expired_all - expiring_all
        selected_all = sum(1 for i in self.root_cert_selected if 0 <= i < total_all)
        self.root_cert_stats.set(
            f"总计: {total_all} | 即将过期: {expiring_all} | 已过期: {expired_all} | "
            f"正常: {normal_all} | 已勾选: {selected_all}"
        )

    def _cert_update_root_selection_ui(self):
        """根据当前可见行更新全选表头，不影响其他筛选条件下已勾选的证书。"""
        visible = list(self.root_cert_tree.get_children())
        selected_visible = sum(1 for item in visible if int(item) in self.root_cert_selected)
        if visible and selected_visible == len(visible):
            marker = '[X]'
        elif selected_visible:
            marker = '[-]'
        else:
            marker = '[ ]'
        self.root_cert_tree.heading('select', text=f'{marker} 全选')

    def _cert_on_root_tree_click(self, event):
        """点击第一列切换单条证书勾选状态。"""
        if (self.root_cert_tree.identify_region(event.x, event.y) == 'cell'
                and self.root_cert_tree.identify_column(event.x) == '#1'):
            item = self.root_cert_tree.identify_row(event.y)
            if item:
                index = int(item)
                if index in self.root_cert_selected:
                    self.root_cert_selected.remove(index)
                else:
                    self.root_cert_selected.add(index)
                values = list(self.root_cert_tree.item(item, 'values'))
                values[0] = '[X]' if index in self.root_cert_selected else '[ ]'
                self.root_cert_tree.item(item, values=tuple(values))
                self._cert_update_root_stats()
                self._cert_update_root_selection_ui()
            return 'break'
        return None

    def _cert_toggle_all_root(self):
        """全选或取消全选当前筛选、搜索条件下显示的证书。"""
        visible = list(self.root_cert_tree.get_children())
        if not visible:
            return
        indices = {int(item) for item in visible}
        if indices and indices.issubset(self.root_cert_selected):
            self.root_cert_selected.difference_update(indices)
        else:
            self.root_cert_selected.update(indices)
        self._cert_refresh_root_tree()

    def _cert_on_root_select(self, event):
        """选中根证书显示详情"""
        selection = self.root_cert_tree.selection()
        if not selection:
            return
        
        idx = int(selection[0])
        if idx >= len(self.root_cert_results):
            return
        
        cert = self.root_cert_results[idx]
        self._cert_show_root_detail(cert)

    def _cert_show_root_detail(self, cert):
        """显示根证书详情"""
        self.root_cert_detail.config(state="normal")
        self.root_cert_detail.delete(1.0, tk.END)
        
        text = f"系统根证书 (CA)\n"
        text += f"{'─' * 50}\n\n"
        
        filename = cert.filename if cert.filename else f"{cert.sha1[:8].replace(':', '')}.0"
        text += f"文件 文件名: {filename}\n"
        
        text += f"\n[基本信息]\n"
        text += f"  主题:    {cert.subject}\n"
        text += f"  颁发者:  {cert.issuer}\n"
        text += f"  序列号:  {cert.serial_number}\n\n"
        
        text += f"[指纹]\n"
        text += f"  MD5:     {cert.md5}\n"
        text += f"  SHA1:    {cert.sha1}\n"
        text += f"  SHA256:  {cert.sha256}\n\n"
        
        text += f"[有效期]\n"
        text += f"  生效:    {cert.not_before.strftime('%Y-%m-%d') if cert.not_before else 'N/A'}\n"
        text += f"  过期:    {cert.not_after.strftime('%Y-%m-%d') if cert.not_after else 'N/A'}\n"
        text += f"  状态:    {cert.status_text} {cert.status_icon}\n\n"
        
        text += f"[技术信息]\n"
        text += f"  签名算法: {cert.signature_algorithm}\n"
        text += f"  公钥算法: {cert.public_key_algorithm}\n\n"
        
        text += f"[证书路径]\n  {cert.filename or '未知'}\n"
        
        self.root_cert_detail.insert(tk.END, text)
        self.root_cert_detail.config(state="disabled")

    def _cert_export_root_csv(self):
        """导出根证书CSV"""
        if not self.root_cert_results:
            messagebox.showwarning("提示", "列表为空，请先扫描根证书")
            return
        
        path = filedialog.asksaveasfilename(
            title="导出根证书CSV",
            defaultextension=".csv",
            filetypes=[("CSV 文件", "*.csv")]
        )
        if not path:
            return
        
        import csv
        with open(path, 'w', newline='', encoding='utf-8-sig') as f:
            writer = csv.writer(f)
            writer.writerow([
                '文件名', '证书主题', '颁发者', 'SHA1', 'SHA256', '序列号',
                '生效日期', '过期日期', '状态', '公钥算法', '签名算法'
            ])
            for i, cert in enumerate(self.root_cert_results):
                filename = cert.filename or (f"{cert.sha1[:8].replace(':', '')}.0" if cert.sha1 else f"cert_{i}.0")
                writer.writerow([
                    filename,
                    cert.subject,
                    cert.issuer,
                    cert.sha1,
                    cert.sha256,
                    cert.serial_number,
                    cert.not_before.strftime('%Y-%m-%d') if cert.not_before else '',
                    cert.not_after.strftime('%Y-%m-%d') if cert.not_after else '',
                    cert.status_text,
                    cert.public_key_algorithm,
                    cert.signature_algorithm
                ])
        messagebox.showinfo("导出成功", f"已导出到:\n{path}")

    def _cert_export_root_txt(self):
        """导出根证书TXT"""
        if not self.root_cert_results:
            messagebox.showwarning("提示", "列表为空，请先扫描根证书")
            return
        
        path = filedialog.asksaveasfilename(
            title="导出根证书TXT",
            defaultextension=".txt",
            filetypes=[("文本文件", "*.txt")]
        )
        if not path:
            return
        
        with open(path, 'w', encoding='utf-8') as f:
            f.write("=" * 60 + "\n")
            f.write("系统根证书 (CA) 扫描报告\n")
            f.write(f"生成时间: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n")
            f.write("=" * 60 + "\n\n")
            f.write("扫描路径: Android 系统、APEX、厂商及用户证书目录\n")
            f.write(f"证书总数: {len(self.root_cert_results)}\n\n")
            
            for i, cert in enumerate(self.root_cert_results):
                filename = cert.filename or (f"{cert.sha1[:8].replace(':', '')}.0" if cert.sha1 else f"cert_{i}.0")
                f.write(f"\n{'─' * 60}\n")
                f.write(f"[证书 #{i+1}] {filename}\n")
                f.write(f"  主题:    {cert.subject}\n")
                f.write(f"  颁发者:  {cert.issuer}\n")
                f.write(f"  SHA1:    {cert.sha1}\n")
                f.write(f"  SHA256:  {cert.sha256}\n")
                f.write(f"  序列号:  {cert.serial_number}\n")
                f.write(f"  生效:    {cert.not_before.strftime('%Y-%m-%d') if cert.not_before else 'N/A'}\n")
                f.write(f"  过期:    {cert.not_after.strftime('%Y-%m-%d') if cert.not_after else 'N/A'}\n")
                f.write(f"  状态:    {cert.status_text} {cert.status_icon}\n")
                f.write(f"  公钥算法: {cert.public_key_algorithm}\n")
                f.write(f"  签名算法: {cert.signature_algorithm}\n")
        messagebox.showinfo("导出成功", f"已导出到:\n{path}")

    @staticmethod
    def _cert_root_remote_path(cert):
        """从扫描显示文本还原设备端证书路径。"""
        value = cert.filename or ''
        if value.endswith(')') and ' (' in value:
            value = value.rsplit(' (', 1)[0]
        return value

    def _cert_export_selected_root_files(self):
        """将全部已勾选证书的原始 DER/PEM 字节导出到所选目录。"""
        selected = sorted(i for i in self.root_cert_selected if 0 <= i < len(self.root_cert_results))
        if not selected:
            messagebox.showwarning("提示", "请先勾选需要导出的证书")
            return
        output_dir = filedialog.askdirectory(title="选择证书源文件导出目录")
        if not output_dir:
            return
        output_dir = Path(output_dir)
        output_dir.mkdir(parents=True, exist_ok=True)

        exported = []
        errors = []
        used_names = set()
        for index in selected:
            cert = self.root_cert_results[index]
            remote_path = self._cert_root_remote_path(cert)
            filename = Path(remote_path).name or f'certificate_{index + 1}.0'
            filename = re.sub(r'[<>:"/\\|?*\x00-\x1f]', '_', filename)
            if filename.casefold() in used_names:
                path_hash = hashlib.sha256(remote_path.encode('utf-8')).hexdigest()[:8]
                source = Path(filename)
                filename = f'{source.stem}_{path_hash}{source.suffix}'
            used_names.add(filename.casefold())
            target = output_dir / filename
            try:
                data = cert.raw_cert
                if not data and remote_path:
                    path_hash = hashlib.sha256(remote_path.encode('utf-8')).hexdigest()[:12]
                    cached = (self.work_dir / 'root_cert_scan' / 'root_certs' /
                              f'{path_hash}_{Path(remote_path).name}')
                    if cached.is_file():
                        data = cached.read_bytes()
                if not data:
                    raise RuntimeError('未找到证书原始字节或本地缓存')
                target.write_bytes(data)
                exported.append(target)
            except Exception as exc:
                errors.append(f'{remote_path or filename}: {exc}')

        self.root_cert_status.set(
            f'证书文件导出完成 | 成功 {len(exported)} 个 | 失败 {len(errors)} 个'
        )
        summary = f'已勾选 {len(selected)} 个，成功导出 {len(exported)} 个，失败 {len(errors)} 个。\n\n目录：\n{output_dir}'
        if errors:
            summary += '\n\n失败原因：\n' + '\n'.join(errors[:5])
            messagebox.showwarning('导出完成（部分失败）', summary)
        else:
            messagebox.showinfo('导出成功', summary)

    def _cert_update_root_device_status(self):
        """兼容两个页面的设备来源，并同步根证书页状态和下拉框。"""
        serial = self._get_shared_adb_serial()
        if serial:
            self.root_device_status_label.config(
                text=f"设备状态: 已连接 ({serial})", foreground="green",
            )
            if not getattr(self, '_root_cert_scanning', False):
                self.root_cert_status.set("设备已连接")
            if hasattr(self, 'root_device_var'):
                selected_display = next(
                    (text for text, value in self.root_device_display_map.items()
                     if value == serial), '',
                )
                if selected_display:
                    self.root_device_var.set(selected_display)
        else:
            self.root_device_status_label.config(
                text="设备状态: 未连接", foreground="red",
            )
            self.root_cert_status.set("设备未连接，可直接点击「自动连接ADB」")


def main():
    root = tk.Tk()
    try:
        from ctypes import windll
        windll.shcore.SetProcessDpiAwareness(1)
    except:
        pass
    # 使用 Windows 原生浅色主题，与串口调试工具的控件风格保持一致
    style = ttk.Style()
    for native_theme in ('vista', 'xpnative'):
        if native_theme in style.theme_names():
            style.theme_use(native_theme)
            break
    app = APKResignerGUI(root)
    root.mainloop()


if __name__ == '__main__':
    main()
