#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""车机 bin/lib 文件导出与 ELF/PE 调试符号检测页签。"""

import hashlib
import os
import shlex
import struct
import threading
import time
import zipfile
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path, PurePosixPath
import tkinter as tk
from tkinter import ttk, filedialog, messagebox


EXPORT_PARTITIONS = (
    '/apex', '/early_services', '/odm', '/product',
    '/system', '/system_ext', '/vendor',
)


@dataclass
class SymbolResult:
    """单个二进制文件的调试符号检测结果。"""

    relative_path: str
    full_path: str
    binary_type: str
    stripped: bool
    has_debug: bool
    binary_format: str
    size: int
    size_text: str
    error: str = ''

    @property
    def symbols_text(self):
        if self.error:
            return '检测异常'
        return 'No Symbols' if self.stripped else 'Symbols'


def is_nonconforming_symbol(item):
    """发布版不符项：有符号表或有调试段；解析异常仅列入人工复核。"""
    return bool(not item.error and (not item.stripped or item.has_debug))


def read_elf_info(path):
    """返回 (是否ELF, 位数, 是否剥离, 是否有调试段, ELF类型, 错误)。"""
    try:
        with open(path, 'rb') as stream:
            header = stream.read(64)
            if len(header) < 16 or header[:4] != b'\x7fELF':
                return False, 0, False, False, '', 'not elf'
            if header[4] not in (1, 2) or header[5] not in (1, 2):
                return True, 0, False, False, '', 'unsupported ELF class or endian'

            bits = 64 if header[4] == 2 else 32
            endian = '<' if header[5] == 1 else '>'
            if len(header) < (64 if bits == 64 else 52):
                return True, bits, False, False, '', 'truncated ELF header'

            e_type = struct.unpack(endian + 'H', header[16:18])[0]
            type_name = {0: 'NONE', 1: 'REL', 2: 'EXEC', 3: 'DYN', 4: 'CORE'}.get(
                e_type, hex(e_type)
            )
            if bits == 32:
                e_shoff = struct.unpack(endian + 'I', header[32:36])[0]
                e_shentsize, e_shnum, e_shstrndx = struct.unpack(
                    endian + 'HHH', header[46:52]
                )
            else:
                e_shoff = struct.unpack(endian + 'Q', header[40:48])[0]
                e_shentsize, e_shnum, e_shstrndx = struct.unpack(
                    endian + 'HHH', header[58:64]
                )

            if e_shoff == 0 or e_shentsize == 0:
                return True, bits, True, False, type_name, ''

            stream.seek(e_shoff)
            section_zero = stream.read(e_shentsize)
            if len(section_zero) < e_shentsize:
                raise ValueError('truncated section header 0')

            # ELF 扩展计数：e_shnum=0 时，真实数量在 section 0 的 sh_size。
            if e_shnum == 0:
                count_offset = 32 if bits == 64 else 20
                count_format = endian + ('Q' if bits == 64 else 'I')
                count_size = 8 if bits == 64 else 4
                e_shnum = struct.unpack(
                    count_format,
                    section_zero[count_offset:count_offset + count_size],
                )[0]
            # 扩展字符串表索引：SHN_XINDEX 时读取 section 0 的 sh_link。
            if e_shstrndx == 0xFFFF:
                link_offset = 40 if bits == 64 else 24
                e_shstrndx = struct.unpack(
                    endian + 'I', section_zero[link_offset:link_offset + 4]
                )[0]
            if e_shnum == 0:
                return True, bits, True, False, type_name, ''
            if e_shnum > 200000:
                raise ValueError(f'unreasonable section count: {e_shnum}')

            stream.seek(e_shoff)
            section_headers = stream.read(e_shentsize * e_shnum)
            if len(section_headers) < e_shentsize * e_shnum:
                raise ValueError('truncated section headers')

            def section(index):
                start = index * e_shentsize
                return section_headers[start:start + e_shentsize]

            def section_offset_and_size(header_data):
                if bits == 64:
                    return struct.unpack(endian + 'QQ', header_data[24:40])
                return struct.unpack(endian + 'II', header_data[16:24])

            shstrtab = b''
            if 0 < e_shstrndx < e_shnum:
                string_header = section(e_shstrndx)
                string_offset, string_size = section_offset_and_size(string_header)
                if string_size > 64 * 1024 * 1024:
                    raise ValueError('section string table is too large')
                stream.seek(string_offset)
                shstrtab = stream.read(string_size)

            def section_name(index):
                if not shstrtab:
                    return ''
                data = section(index)
                if len(data) < 4:
                    return ''
                name_offset = struct.unpack(endian + 'I', data[:4])[0]
                if name_offset >= len(shstrtab):
                    return ''
                end = shstrtab.find(b'\x00', name_offset)
                if end < 0:
                    end = len(shstrtab)
                return shstrtab[name_offset:end].decode('latin1', errors='replace')

            has_symtab = False
            has_debug = False
            for index in range(e_shnum):
                data = section(index)
                if len(data) >= 8:
                    section_type = struct.unpack(endian + 'I', data[4:8])[0]
                    if section_type == 2:  # SHT_SYMTAB，不依赖节名称是否可读。
                        has_symtab = True
                name = section_name(index)
                if name == '.symtab':
                    has_symtab = True
                if (name.startswith(('.debug_', '.zdebug_')) or
                        name in ('.gnu_debugdata', '.gnu_debuglink')):
                    has_debug = True
            return True, bits, not has_symtab, has_debug, type_name, ''
    except Exception as exc:
        return True, 0, False, False, '', f'parse err: {exc}'


def read_pe_info(path):
    """返回 (是否PE, 位数, 是否剥离, 错误)，按 COFF 符号表指针和数量判断。"""
    try:
        with open(path, 'rb') as stream:
            if stream.read(2) != b'MZ':
                return False, 0, False, ''
            stream.seek(0x3C)
            pe_offset_data = stream.read(4)
            if len(pe_offset_data) != 4:
                return False, 0, False, ''
            pe_offset = struct.unpack('<I', pe_offset_data)[0]
            stream.seek(pe_offset)
            if stream.read(4) != b'PE\x00\x00':
                return False, 0, False, ''
            coff = stream.read(20)
            if len(coff) != 20:
                return True, 0, False, 'truncated PE COFF header'
            machine = struct.unpack('<H', coff[:2])[0]
            symbol_offset = struct.unpack('<I', coff[8:12])[0]
            symbol_count = struct.unpack('<I', coff[12:16])[0]
            bits = 64 if machine in (0x8664, 0xAA64) else 32
            return True, bits, symbol_offset == 0 or symbol_count == 0, ''
    except Exception as exc:
        return False, 0, False, str(exc)


def fmt_size(size):
    for unit in ('B', 'KB', 'MB', 'GB'):
        if size < 1024:
            return f'{size:.1f}{unit}'
        size /= 1024
    return f'{size:.1f}GB'


def scan_symbol_directory(folder, elf_only=False):
    """递归检测目录内全部 ELF/PE，不限制结果条数。"""
    root = Path(folder).expanduser().resolve()
    if not root.is_dir():
        raise ValueError(f'不是有效文件夹：{root}')

    results = []
    skipped = 0
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames.sort()
        filenames.sort()
        for filename in filenames:
            path = Path(dirpath) / filename
            try:
                size = path.stat().st_size
            except OSError:
                skipped += 1
                continue

            is_elf, bits, stripped, has_debug, elf_type, error = read_elf_info(path)
            if is_elf:
                results.append(SymbolResult(
                    relative_path=os.path.relpath(path, root),
                    full_path=str(path),
                    binary_type=f'ELF{bits}' if bits else 'ELF',
                    stripped=stripped,
                    has_debug=has_debug,
                    binary_format=elf_type,
                    size=size,
                    size_text=fmt_size(size),
                    error=error,
                ))
                continue

            if not elf_only:
                is_pe, pe_bits, pe_stripped, pe_error = read_pe_info(path)
                if is_pe:
                    results.append(SymbolResult(
                        relative_path=os.path.relpath(path, root),
                        full_path=str(path),
                        binary_type=f'PE{pe_bits}' if pe_bits else 'PE',
                        stripped=pe_stripped,
                        has_debug=False,
                        binary_format='',
                        size=size,
                        size_text=fmt_size(size),
                        error=pe_error,
                    ))
                    continue
            skipped += 1

    # 与原脚本一致：ELF64 优先、未剥离优先，路径排序保证结果稳定。
    results.sort(key=lambda item: (
        item.binary_type != 'ELF64', bool(item.error), item.stripped,
        item.relative_path.casefold(),
    ))
    return root, results, skipped


def build_symbol_report(root, results, skipped):
    """生成完整报告，明确区分符合项、不符项和待人工复核项。"""
    lines = [
        'Debug symbol check report',
        f'Scan dir : {root}',
        f'Time     : {datetime.now():%Y-%m-%d %H:%M:%S}',
        f'Checked  : {len(results)} files (skipped {skipped} non-binary)',
        'No Symbols means no symbol table; Debug reports separate debug sections',
        '判定规则：No Symbols 且无调试段为符合项；Symbols（有符号表）或存在调试段为不符项；检测异常需人工复核',
        '=' * 110,
    ]
    width = max([len(item.relative_path) for item in results] + [20])
    lines.append(
        f'{"File":<{width}} {"Type":<7} {"Symbols":<12} '
        f'{"Debug":<8} {"Format":<8} Size'
    )
    lines.append('-' * 110)
    for item in results:
        lines.append(
            f'{item.relative_path:<{width}} {item.binary_type:<7} '
            f'{item.symbols_text:<12} {"yes" if item.has_debug else "-":<8} '
            f'{item.binary_format:<8} {item.size_text}'
        )
    error_count = sum(bool(item.error) for item in results)
    stripped_count = sum(item.stripped and not item.error for item in results)
    symbol_count = sum(not item.stripped and not item.error for item in results)
    nonconforming_count = sum(is_nonconforming_symbol(item) for item in results)
    compliant_count = len(results) - error_count - nonconforming_count
    lines.extend([
        '=' * 110,
        f'Total: {len(results)}   Symbols: {symbol_count}   '
        f'No Symbols: {stripped_count}   Errors: {error_count}',
        f'符合项: {compliant_count}   不符项: {nonconforming_count}   '
        f'待人工复核: {error_count}',
    ])
    errors = [item for item in results if item.error]
    if errors:
        lines.extend(['', '检测异常详情（待人工复核，不计入符合项或确认不符项）：'])
        lines.extend(f'{item.relative_path}: {item.error}' for item in errors)
    return '\n'.join(lines) + '\n'


def package_nonconforming_files(root, results, output_path, report_text='', progress=None):
    """打包全部不符项原文件，保留相对目录并写入清单；单文件失败不中断。"""
    items = [item for item in results if is_nonconforming_symbol(item)]
    if not items:
        raise ValueError('本次检测没有 Symbols 或含调试段的确认不符项')

    root = Path(root).expanduser().resolve()
    output_path = Path(output_path).expanduser().resolve()
    output_path.parent.mkdir(parents=True, exist_ok=True)
    temporary_path = output_path.with_name(output_path.name + '.tmp')
    errors = []
    records = []
    packed_count = 0
    used_names = set()

    def notify(text):
        if progress:
            progress(text)

    def archive_name_for(item):
        # ZIP 内统一使用 /；去除绝对路径及 ..，避免解压时越过目标目录。
        raw_name = str(item.relative_path).replace('\\', '/')
        parts = [part for part in raw_name.split('/') if part not in ('', '.', '..')]
        if not parts:
            parts = [Path(item.full_path).name or 'unnamed_binary']
        base_name = '/'.join(parts)
        candidate = base_name
        counter = 1
        while candidate.casefold() in used_names:
            digest = hashlib.sha256(
                f'{item.full_path}|{item.relative_path}|{counter}'.encode('utf-8')
            ).hexdigest()[:8]
            path = PurePosixPath(base_name)
            candidate = str(path.with_name(f'{path.stem}_{digest}{path.suffix}'))
            counter += 1
        used_names.add(candidate.casefold())
        return candidate

    try:
        with zipfile.ZipFile(
            temporary_path, 'w', compression=zipfile.ZIP_DEFLATED, allowZip64=True,
        ) as archive:
            total = len(items)
            for index, item in enumerate(items, 1):
                archive_name = archive_name_for(item)
                try:
                    source = Path(item.full_path)
                    if not source.is_file():
                        raise FileNotFoundError('源文件不存在或不是普通文件')
                    archive.write(source, archive_name)
                    packed_count += 1
                    records.append(
                        f'[已打包] {item.relative_path}｜{item.symbols_text}｜'
                        f'调试段：{"yes" if item.has_debug else "-"}｜'
                        f'{item.binary_type}｜{item.size_text}｜ZIP路径：{archive_name}｜'
                        f'源文件：{item.full_path}'
                    )
                except Exception as exc:
                    detail = f'{item.relative_path}: {exc}'
                    errors.append(detail)
                    records.append(
                        f'[打包失败] {item.relative_path}｜{item.symbols_text}｜'
                        f'源文件：{item.full_path}｜原因：{exc}'
                    )
                if index == total or index % 10 == 0:
                    notify(
                        f'正在打包不符项：{index}/{total}｜成功 {packed_count}｜'
                        f'失败 {len(errors)}'
                    )

            manifest = [
                '调试符不符项打包清单',
                f'扫描目录：{root}',
                f'生成时间：{datetime.now():%Y-%m-%d %H:%M:%S}',
                '判定规则：Symbols（有符号表）或存在调试段为确认不符项；No Symbols 且无调试段为符合项；检测异常仅人工复核，不打包',
                f'不符项总数：{len(items)}',
                f'成功打包：{packed_count}',
                f'打包失败：{len(errors)}',
                '=' * 100,
                *records,
            ]
            archive.writestr('不符项清单.txt', '\n'.join(manifest) + '\n')
            if report_text:
                archive.writestr('完整检测报告.txt', report_text)

        os.replace(temporary_path, output_path)
    except Exception:
        if temporary_path.exists():
            temporary_path.unlink()
        raise

    return {
        'output_path': str(output_path),
        'total': len(items),
        'packed_count': packed_count,
        'fail_count': len(errors),
        'errors': errors,
    }


class DebugSymbolExporter:
    """按原 BAT 规则导出车机 bin/lib 文件，并保留设备端父目录。"""

    def __init__(self, adb_manager):
        self.adb_manager = adb_manager

    @staticmethod
    def _valid_remote_path(path):
        if not path.startswith('/') or '\x00' in path:
            return False
        pure = PurePosixPath(path)
        if '..' in pure.parts:
            return False
        if not any(path == root or path.startswith(root + '/') for root in EXPORT_PARTITIONS):
            return False
        return '/bin/' in path or '/lib/' in path

    def export(self, output_root, progress=None):
        def notify(text):
            if progress:
                progress(text)

        adb = self.adb_manager
        if not adb or not adb.selected_device:
            raise RuntimeError('请先在「APK签名工具」或「证书扫描」页连接并选择设备')

        output_root = Path(output_root).expanduser().resolve()
        output_root.mkdir(parents=True, exist_ok=True)
        timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
        output_dir = output_root / f'export_{timestamp}'
        suffix = 1
        while output_dir.exists():
            output_dir = output_root / f'export_{timestamp}_{suffix:02d}'
            suffix += 1
        output_dir.mkdir(parents=True)

        notify('正在等待 ADB 设备...')
        wait_result = adb._run(['wait-for-device'], timeout=60)
        if wait_result[0] != 0:
            raise RuntimeError(f'等待设备失败：{wait_result[2] or wait_result[1]}')

        notify('正在执行 adb root...')
        root_result = adb._run(['root'], timeout=30)
        if root_result[0] != 0:
            raise RuntimeError(f'adb root 失败：{root_result[2] or root_result[1]}')
        time.sleep(3)
        wait_result = adb._run(['wait-for-device'], timeout=60)
        if wait_result[0] != 0:
            raise RuntimeError(f'adb root 后等待设备失败：{wait_result[2] or wait_result[1]}')

        notify('正在扫描车机七个分区的 bin/lib 文件...')
        find_command = (
            "find /apex /early_services /odm /product /system /system_ext /vendor "
            "-type f -path '*/bin/*' -o -type f -path '*/lib/*' | tr -d '\\r'"
        )
        list_result = adb._run(['exec-out', find_command], timeout=300)
        if list_result[0] != 0:
            raise RuntimeError(f'获取车机文件列表失败：{list_result[2] or list_result[1]}')
        remote_paths = sorted({
            line.strip() for line in list_result[1].splitlines()
            if self._valid_remote_path(line.strip())
        })
        if not remote_paths:
            raise RuntimeError('未找到 bin/lib 文件，请检查 root 权限、设备分区和 ADB 输出')

        success_count = 0
        errors = []
        local_paths = []
        temporary_remote = '/data/local/tmp/symsrc'
        total = len(remote_paths)
        for index, remote_path in enumerate(remote_paths, 1):
            pure = PurePosixPath(remote_path)
            local_path = output_dir.joinpath(*pure.parts[1:])
            local_path.parent.mkdir(parents=True, exist_ok=True)
            pull_result = adb._run(['pull', remote_path, str(local_path)], timeout=120)
            pulled = (
                pull_result[0] == 0 and local_path.is_file()
                and local_path.stat().st_size > 0
            )
            detail = pull_result[2] or pull_result[1]

            if not pulled:
                if local_path.exists() and local_path.stat().st_size == 0:
                    local_path.unlink()
                # 原 BAT 的回退路径：先复制到 /data/local/tmp，再 pull。
                setup_command = (
                    f'rm -f {temporary_remote} && cp {shlex.quote(remote_path)} '
                    f'{temporary_remote} && chmod 644 {temporary_remote}'
                )
                setup_result = adb._run(['shell', setup_command], timeout=60)
                try:
                    if setup_result[0] == 0:
                        fallback_result = adb._run(
                            ['pull', temporary_remote, str(local_path)], timeout=120
                        )
                        pulled = (
                            fallback_result[0] == 0 and local_path.is_file()
                            and local_path.stat().st_size > 0
                        )
                        if fallback_result[2] or fallback_result[1]:
                            detail = fallback_result[2] or fallback_result[1]
                    else:
                        detail = setup_result[2] or setup_result[1] or detail
                finally:
                    adb._run(['shell', f'rm -f {temporary_remote}'], timeout=30)

            if pulled:
                success_count += 1
                local_paths.append(str(local_path))
            else:
                if local_path.exists() and local_path.stat().st_size == 0:
                    local_path.unlink()
                errors.append(f'{remote_path}: {detail or "本地文件不存在或为空"}')
            if index == total or index % 25 == 0:
                notify(
                    f'正在导出：{index}/{total}｜成功 {success_count}｜'
                    f'失败 {len(errors)}'
                )

        return {
            'output_dir': str(output_dir),
            'total': total,
            'success_count': success_count,
            'fail_count': len(errors),
            'local_paths': local_paths,
            'errors': errors,
        }


class DebugSymbolFrame(ttk.Frame):
    """上部车机导出、中部目录检测、下部完整结果显示。"""

    FILTER_VALUES = ('全部显示', '不符项', 'Symbols', 'No Symbols', '含调试段', '检测异常')

    def __init__(self, parent, app):
        super().__init__(parent, padding=10)
        self.app = app
        self.symbol_results = []
        self.symbol_skipped = 0
        self.symbol_report_text = ''
        self.symbol_scan_root = None
        self._symbol_export_running = False
        self._symbol_scan_running = False
        self._symbol_zip_running = False

        self.columnconfigure(0, weight=1)
        self.rowconfigure(2, weight=1)
        self._build_export_area()
        self._build_detect_area()
        self._build_result_area()
        self.refresh_device_status()

    def _build_export_area(self):
        frame = ttk.LabelFrame(self, text='1. 导出车机文件（bin/lib，保留父目录）', padding=10)
        frame.grid(row=0, column=0, sticky='ew', pady=(0, 8))
        frame.columnconfigure(1, weight=1)

        self.symbol_device_var = tk.StringVar(value='设备状态：未连接')
        self.symbol_device_label = ttk.Label(
            frame, textvariable=self.symbol_device_var,
            foreground='red', font=('Microsoft YaHei', 10, 'bold'),
        )
        self.symbol_device_label.grid(row=0, column=0, columnspan=4, sticky='w', pady=(0, 6))

        ttk.Label(frame, text='导出根目录：').grid(row=1, column=0, sticky='w', padx=(0, 5))
        default_export = Path(self.app.work_dir) / 'debug_symbol_exports'
        self.symbol_export_dir_var = tk.StringVar(value=str(default_export))
        ttk.Entry(frame, textvariable=self.symbol_export_dir_var).grid(
            row=1, column=1, sticky='ew', padx=5
        )
        ttk.Button(frame, text='浏览...', command=self._browse_export_dir, width=10).grid(
            row=1, column=2, padx=4
        )
        self.symbol_export_button = ttk.Button(
            frame, text='导出车机文件', command=self._start_export, width=16
        )
        self.symbol_export_button.grid(row=1, column=3, padx=(8, 0))

        ttk.Label(
            frame,
            text='范围：/apex、/early_services、/odm、/product、/system、/system_ext、/vendor；每次生成独立 export_时间戳 目录。',
            foreground='#555',
        ).grid(row=2, column=0, columnspan=4, sticky='w', pady=(7, 2))
        self.symbol_export_status_var = tk.StringVar(
            value='导出完成后，新目录会自动填入下方检测文件夹。'
        )
        ttk.Label(
            frame, textvariable=self.symbol_export_status_var, foreground='#0067C0'
        ).grid(row=3, column=0, columnspan=4, sticky='w', pady=(3, 0))

    def _build_detect_area(self):
        frame = ttk.LabelFrame(self, text='2. 调试符文件夹与检测', padding=10)
        frame.grid(row=1, column=0, sticky='ew', pady=(0, 8))
        frame.columnconfigure(1, weight=1)

        ttk.Label(frame, text='检测文件夹：').grid(row=0, column=0, sticky='w', padx=(0, 5))
        self.symbol_folder_var = tk.StringVar()
        ttk.Entry(frame, textvariable=self.symbol_folder_var).grid(
            row=0, column=1, sticky='ew', padx=5
        )
        ttk.Button(frame, text='选择本地文件夹', command=self._browse_detect_dir, width=16).grid(
            row=0, column=2, padx=4
        )
        self.symbol_detect_button = ttk.Button(
            frame, text='开始检测', command=self._start_detection, width=14
        )
        self.symbol_detect_button.grid(row=0, column=3, padx=(8, 0))

        self.symbol_elf_only_var = tk.BooleanVar(value=False)
        ttk.Checkbutton(
            frame, text='仅检测 ELF（跳过 PE exe/dll）',
            variable=self.symbol_elf_only_var,
        ).grid(row=1, column=0, columnspan=2, sticky='w', pady=(6, 2))
        ttk.Label(
            frame, text='递归扫描全部文件，不限制条数；PE 按 COFF 符号表判定（不含外部 PDB）。', foreground='#555'
        ).grid(row=1, column=2, columnspan=2, sticky='w', padx=5, pady=(6, 2))

        self.symbol_progress = ttk.Progressbar(frame, mode='indeterminate')
        self.symbol_progress.grid(row=2, column=0, columnspan=4, sticky='ew', pady=(5, 3))
        self.symbol_detect_status_var = tk.StringVar(value='请选择车机导出目录或任意本地文件夹。')
        ttk.Label(
            frame, textvariable=self.symbol_detect_status_var, foreground='#0067C0'
        ).grid(row=3, column=0, columnspan=4, sticky='w')

    def _build_result_area(self):
        frame = ttk.LabelFrame(
            self,
            text='3. 检测结果（No Symbols 且无调试段＝符合；Symbols／含调试段＝不符；异常需复核）',
            padding=8,
        )
        frame.grid(row=2, column=0, sticky='nsew')
        frame.columnconfigure(0, weight=1)
        frame.rowconfigure(1, weight=1)

        toolbar = ttk.Frame(frame)
        toolbar.grid(row=0, column=0, sticky='ew', pady=(0, 6))
        # 操作按钮靠右，筛选与搜索靠左，窄窗口下优先保留主要操作。
        self.symbol_zip_button = ttk.Button(
            toolbar, text='打包不符项ZIP', command=self._start_zip_pack, width=17,
        )
        self.symbol_zip_button.pack(side=tk.RIGHT)
        ttk.Button(
            toolbar, text='导出检测报告', command=self._export_report, width=14,
        ).pack(side=tk.RIGHT, padx=(0, 6))

        ttk.Label(toolbar, text='筛选：').pack(side=tk.LEFT)
        self.symbol_filter_var = tk.StringVar(value='全部显示')
        filter_combo = ttk.Combobox(
            toolbar, textvariable=self.symbol_filter_var,
            values=self.FILTER_VALUES, state='readonly', width=12,
        )
        filter_combo.pack(side=tk.LEFT, padx=(0, 4))
        filter_combo.bind('<<ComboboxSelected>>', lambda _event: self._refresh_results())
        ttk.Button(toolbar, text='全部显示', command=self.show_all_results, width=10).pack(
            side=tk.LEFT, padx=(0, 4)
        )
        ttk.Button(
            toolbar, text='仅看不符项', command=self.show_nonconforming_results, width=12,
        ).pack(side=tk.LEFT)
        ttk.Label(toolbar, text='搜索：').pack(side=tk.LEFT, padx=(12, 0))
        self.symbol_search_var = tk.StringVar()
        self.symbol_search_var.trace_add('write', lambda *_args: self._refresh_results())
        ttk.Entry(toolbar, textvariable=self.symbol_search_var, width=24).pack(
            side=tk.LEFT, padx=(0, 4)
        )

        tree_frame = ttk.Frame(frame)
        tree_frame.grid(row=1, column=0, sticky='nsew')
        tree_frame.columnconfigure(0, weight=1)
        tree_frame.rowconfigure(0, weight=1)
        columns = ('file', 'type', 'symbols', 'debug', 'format', 'size')
        self.symbol_tree = ttk.Treeview(
            tree_frame, columns=columns, show='headings', height=15,
        )
        headings = {
            'file': '相对路径（完整显示）',
            'type': '类型',
            'symbols': '符号状态',
            'debug': '调试段',
            'format': 'ELF格式',
            'size': '文件大小',
        }
        widths = {'file': 570, 'type': 80, 'symbols': 115, 'debug': 80, 'format': 85, 'size': 95}
        for column in columns:
            self.symbol_tree.heading(column, text=headings[column])
            self.symbol_tree.column(
                column, width=widths[column], minwidth=60,
                anchor='w', stretch=(column == 'file'),
            )
        self.symbol_tree.grid(row=0, column=0, sticky='nsew')
        vertical = ttk.Scrollbar(tree_frame, orient='vertical', command=self.symbol_tree.yview)
        vertical.grid(row=0, column=1, sticky='ns')
        horizontal = ttk.Scrollbar(tree_frame, orient='horizontal', command=self.symbol_tree.xview)
        horizontal.grid(row=1, column=0, sticky='ew')
        self.symbol_tree.configure(yscrollcommand=vertical.set, xscrollcommand=horizontal.set)
        self.symbol_tree.bind('<<TreeviewSelect>>', self._show_selected_path)
        self.symbol_tree.tag_configure('compliant', foreground='green')
        self.symbol_tree.tag_configure('nonconforming', foreground='#C42B1C')
        self.symbol_tree.tag_configure('error', foreground='#9A5B00')

        self.symbol_stats_var = tk.StringVar(
            value='总计 0｜Symbols 0｜No Symbols 0｜符合项 0｜不符项 0｜异常 0｜含调试段 0｜跳过 0｜当前显示 0'
        )
        ttk.Label(frame, textvariable=self.symbol_stats_var).grid(
            row=2, column=0, sticky='w', pady=(5, 1)
        )
        self.symbol_selected_path_var = tk.StringVar(value='选中结果后在此显示完整本地路径。')
        ttk.Label(
            frame, textvariable=self.symbol_selected_path_var,
            foreground='#555', wraplength=1100,
        ).grid(row=3, column=0, sticky='w', pady=(2, 0))
        self.symbol_package_status_var = tk.StringVar(
            value='ZIP 打包本次检测的全部不符项并保留相对目录，不受当前筛选／搜索影响。'
        )
        ttk.Label(
            frame, textvariable=self.symbol_package_status_var, foreground='#0067C0'
        ).grid(row=4, column=0, sticky='w', pady=(2, 0))

    def refresh_device_status(self):
        adb = getattr(self.app, 'adb_manager', None)
        get_shared = getattr(self.app, '_get_shared_adb_serial', None)
        serial = get_shared() if get_shared else (adb.selected_device if adb else None)
        if adb and serial:
            self.symbol_device_var.set(f'设备状态：已连接（{serial}）')
            self.symbol_device_label.config(foreground='green')
        else:
            self.symbol_device_var.set('设备状态：未连接')
            self.symbol_device_label.config(foreground='red')

    def _browse_export_dir(self):
        folder = filedialog.askdirectory(
            title='选择调试符导出根目录', initialdir=self.symbol_export_dir_var.get()
        )
        if folder:
            self.symbol_export_dir_var.set(folder)

    def _browse_detect_dir(self):
        initial = self.symbol_folder_var.get() or self.symbol_export_dir_var.get()
        folder = filedialog.askdirectory(title='选择本地调试符检测文件夹', initialdir=initial)
        if folder:
            self.symbol_folder_var.set(folder)
            self.symbol_detect_status_var.set('已选择本地文件夹，点击「开始检测」。')

    def _start_export(self):
        if self._symbol_export_running:
            messagebox.showinfo('提示', '已有车机文件导出任务正在执行', parent=self)
            return
        adb = getattr(self.app, 'adb_manager', None)
        get_shared = getattr(self.app, '_get_shared_adb_serial', None)
        serial = get_shared() if get_shared else (adb.selected_device if adb else None)
        if not adb or not serial:
            messagebox.showwarning(
                '提示', '请先在「APK签名工具」或「证书扫描」页连接并选择设备', parent=self
            )
            return
        output_root = self.symbol_export_dir_var.get().strip()
        if not output_root:
            messagebox.showwarning('提示', '请选择导出根目录', parent=self)
            return
        if Path(output_root).exists() and not Path(output_root).is_dir():
            messagebox.showwarning('提示', '导出根目录不是文件夹', parent=self)
            return

        self._symbol_export_running = True
        self.symbol_export_button.config(state='disabled')
        self.symbol_export_status_var.set('正在准备导出，请勿断开 ADB...')

        def worker():
            try:
                exporter = DebugSymbolExporter(adb)
                result = exporter.export(output_root, progress=self._post_export_progress)
            except Exception as exc:
                message = str(exc)
                self.after(0, lambda text=message: self._finish_export(error=text))
            else:
                self.after(0, lambda data=result: self._finish_export(result=data))

        threading.Thread(target=worker, daemon=True).start()

    def _post_export_progress(self, text):
        self.after(0, lambda value=text: self.symbol_export_status_var.set(value))

    def _finish_export(self, result=None, error=''):
        self._symbol_export_running = False
        self.symbol_export_button.config(state='normal')
        self.refresh_device_status()
        if error:
            self.symbol_export_status_var.set(f'导出失败：{error}')
            messagebox.showerror('导出失败', error, parent=self)
            return

        output_dir = result['output_dir']
        self.symbol_folder_var.set(output_dir)
        summary = (
            f"共找到 {result['total']} 个文件，成功 {result['success_count']} 个，"
            f"失败 {result['fail_count']} 个。\n\n导出目录：\n{output_dir}"
        )
        self.symbol_export_status_var.set(
            f"导出完成｜成功 {result['success_count']}｜失败 {result['fail_count']}｜{output_dir}"
        )
        self.symbol_detect_status_var.set('导出目录已填入，可直接点击「开始检测」。')
        if result['errors']:
            details = '\n'.join(result['errors'][:5])
            messagebox.showwarning(
                '导出完成（部分失败）', summary + '\n\n失败示例：\n' + details, parent=self
            )
        else:
            messagebox.showinfo('导出成功', summary, parent=self)

    def _start_detection(self):
        if self._symbol_scan_running:
            messagebox.showinfo('提示', '已有调试符检测任务正在执行', parent=self)
            return
        if self._symbol_zip_running:
            messagebox.showinfo('提示', '不符项 ZIP 正在打包，请等待完成后再重新检测', parent=self)
            return
        folder = self.symbol_folder_var.get().strip()
        if not folder:
            messagebox.showwarning('提示', '请先选择车机导出目录或本地文件夹', parent=self)
            return
        root = Path(folder).expanduser()
        if not root.is_dir():
            messagebox.showwarning('提示', f'检测文件夹不存在：\n{root}', parent=self)
            return

        self._symbol_scan_running = True
        self.symbol_detect_button.config(state='disabled')
        self.symbol_progress.start(12)
        self.symbol_detect_status_var.set('正在递归检测，请稍候...')
        elf_only = bool(self.symbol_elf_only_var.get())

        def worker():
            try:
                scan_root, results, skipped = scan_symbol_directory(root, elf_only=elf_only)
                report_text = build_symbol_report(scan_root, results, skipped)
                report_path = scan_root / 'check_symbols_result.txt'
                report_error = ''
                try:
                    report_path.write_text(report_text, encoding='utf-8')
                except Exception as exc:
                    report_error = str(exc)
            except Exception as exc:
                message = str(exc)
                self.after(0, lambda text=message: self._finish_detection(error=text))
            else:
                self.after(0, lambda: self._finish_detection(
                    scan_root=scan_root,
                    results=results,
                    skipped=skipped,
                    report_text=report_text,
                    report_path=report_path,
                    report_error=report_error,
                ))

        threading.Thread(target=worker, daemon=True).start()

    def _finish_detection(
        self, scan_root=None, results=None, skipped=0, report_text='',
        report_path=None, report_error='', error='',
    ):
        self._symbol_scan_running = False
        self.symbol_detect_button.config(state='normal')
        self.symbol_progress.stop()
        if error:
            self.symbol_detect_status_var.set(f'检测失败：{error}')
            messagebox.showerror('检测失败', error, parent=self)
            return

        self.symbol_scan_root = scan_root
        self.symbol_results = list(results or [])
        self.symbol_skipped = skipped
        self.symbol_report_text = report_text
        self.symbol_filter_var.set('全部显示')
        self.symbol_search_var.set('')
        self._refresh_results()
        status = f'检测完成｜目录：{scan_root}｜结果已全部加载'
        if report_error:
            status += f'｜自动报告写入失败：{report_error}'
            messagebox.showwarning(
                '检测完成', f'检测结果已显示，但自动报告写入失败：\n{report_error}', parent=self
            )
        else:
            status += f'｜报告：{report_path}'
        self.symbol_detect_status_var.set(status)

    def _refresh_results(self):
        if not hasattr(self, 'symbol_tree'):
            return
        self.symbol_tree.delete(*self.symbol_tree.get_children())
        filter_type = self.symbol_filter_var.get()
        keyword = self.symbol_search_var.get().strip().casefold()
        visible_count = 0

        for index, item in enumerate(self.symbol_results):
            if filter_type == '不符项' and not is_nonconforming_symbol(item):
                continue
            if filter_type == 'Symbols' and (item.stripped or item.error):
                continue
            if filter_type == 'No Symbols' and (not item.stripped or item.error):
                continue
            if filter_type == '含调试段' and not item.has_debug:
                continue
            if filter_type == '检测异常' and not item.error:
                continue
            if keyword:
                content = ' '.join((
                    item.relative_path, item.full_path, item.binary_type,
                    item.symbols_text, item.binary_format,
                )).casefold()
                if keyword not in content:
                    continue

            if item.error:
                tag = 'error'
            elif is_nonconforming_symbol(item):
                tag = 'nonconforming'
            else:
                tag = 'compliant'
            self.symbol_tree.insert('', tk.END, iid=str(index), values=(
                item.relative_path,
                item.binary_type,
                item.symbols_text,
                'yes' if item.has_debug else '-',
                item.binary_format or '-',
                item.size_text,
            ), tags=(tag,))
            visible_count += 1

        total = len(self.symbol_results)
        errors = sum(bool(item.error) for item in self.symbol_results)
        stripped = sum(item.stripped and not item.error for item in self.symbol_results)
        symbols = sum(not item.stripped and not item.error for item in self.symbol_results)
        nonconforming = sum(is_nonconforming_symbol(item) for item in self.symbol_results)
        compliant = total - errors - nonconforming
        debug = sum(item.has_debug and not item.error for item in self.symbol_results)
        self.symbol_stats_var.set(
            f'总计 {total}｜Symbols {symbols}｜No Symbols {stripped}｜'
            f'符合项 {compliant}｜不符项 {nonconforming}｜异常 {errors}｜'
            f'含调试段 {debug}｜跳过 {self.symbol_skipped}｜当前显示 {visible_count}'
        )

    def show_all_results(self):
        """清除筛选和搜索，完整显示本次检测的全部结果。"""
        self.symbol_filter_var.set('全部显示')
        self.symbol_search_var.set('')
        self._refresh_results()
        if self.symbol_results:
            first = self.symbol_tree.get_children()[0]
            self.symbol_tree.see(first)

    def show_nonconforming_results(self):
        """显示本次检测的全部不符项，同时清除路径搜索条件。"""
        self.symbol_filter_var.set('不符项')
        self.symbol_search_var.set('')
        self._refresh_results()
        children = self.symbol_tree.get_children()
        if children:
            self.symbol_tree.see(children[0])

    def _show_selected_path(self, _event=None):
        selection = self.symbol_tree.selection()
        if not selection:
            return
        index = int(selection[0])
        if 0 <= index < len(self.symbol_results):
            item = self.symbol_results[index]
            text = item.full_path
            if item.error:
                text += f'｜{item.error}'
            self.symbol_selected_path_var.set(text)

    def _export_report(self):
        if not self.symbol_report_text:
            messagebox.showwarning('提示', '请先执行调试符检测', parent=self)
            return
        path = filedialog.asksaveasfilename(
            parent=self,
            title='导出完整调试符检测报告',
            defaultextension='.txt',
            initialfile='check_symbols_result.txt',
            filetypes=[('文本文件', '*.txt'), ('所有文件', '*.*')],
        )
        if not path:
            return
        try:
            Path(path).write_text(self.symbol_report_text, encoding='utf-8')
        except Exception as exc:
            messagebox.showerror('导出失败', str(exc), parent=self)
            return
        messagebox.showinfo('导出成功', f'完整检测报告已保存到：\n{path}', parent=self)


    def _start_zip_pack(self):
        if self._symbol_zip_running:
            messagebox.showinfo('提示', '已有不符项 ZIP 打包任务正在执行', parent=self)
            return
        if self._symbol_scan_running:
            messagebox.showinfo('提示', '请等待检测完成后再打包不符项', parent=self)
            return
        if not self.symbol_scan_root or not self.symbol_report_text:
            messagebox.showwarning('提示', '请先执行调试符检测', parent=self)
            return

        # 使用结果快照：包括当前被筛选或搜索隐藏的全部不符项。
        items = [item for item in self.symbol_results if is_nonconforming_symbol(item)]
        if not items:
            messagebox.showinfo(
                '提示', '本次检测没有 Symbols 或含调试段的确认不符项', parent=self
            )
            return
        initial_name = f"不符项_{datetime.now():%Y%m%d_%H%M%S}.zip"
        path = filedialog.asksaveasfilename(
            parent=self,
            title='打包全部不符项',
            defaultextension='.zip',
            initialfile=initial_name,
            filetypes=[('ZIP 压缩包', '*.zip'), ('所有文件', '*.*')],
        )
        if not path:
            return

        scan_root = self.symbol_scan_root
        report_text = self.symbol_report_text
        self._symbol_zip_running = True
        self.symbol_zip_button.config(state='disabled')
        self.symbol_progress.start(12)
        self.symbol_package_status_var.set(
            f'正在后台打包 {len(items)} 个不符项，请稍候...'
        )

        def worker():
            try:
                result = package_nonconforming_files(
                    scan_root, items, path, report_text=report_text,
                    progress=self._post_zip_progress,
                )
            except Exception as exc:
                message = str(exc)
                self.after(0, lambda text=message: self._finish_zip_pack(error=text))
            else:
                self.after(0, lambda data=result: self._finish_zip_pack(result=data))

        threading.Thread(target=worker, daemon=True).start()

    def _post_zip_progress(self, text):
        self.after(0, lambda value=text: self.symbol_package_status_var.set(value))

    def _finish_zip_pack(self, result=None, error=''):
        self._symbol_zip_running = False
        self.symbol_zip_button.config(state='normal')
        self.symbol_progress.stop()
        if error:
            self.symbol_package_status_var.set(f'不符项打包失败：{error}')
            messagebox.showerror('打包失败', error, parent=self)
            return

        output_path = result['output_path']
        self.symbol_package_status_var.set(
            f"ZIP 打包完成｜不符项 {result['total']}｜成功 {result['packed_count']}｜"
            f"失败 {result['fail_count']}｜{output_path}"
        )
        summary = (
            f"不符项总数：{result['total']}\n"
            f"成功打包：{result['packed_count']}\n"
            f"打包失败：{result['fail_count']}\n\n"
            f"ZIP 文件：\n{output_path}"
        )
        if result['errors']:
            details = '\n'.join(result['errors'][:5])
            messagebox.showwarning(
                '打包完成（部分失败）', summary + '\n\n失败示例：\n' + details, parent=self
            )
        else:
            messagebox.showinfo('打包成功', summary, parent=self)
