#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
APK证书扫描器 - 纯Python证书解析
支持V1/V2/V3签名证书提取与对比
"""

import os
import io
import zipfile
import hashlib
import struct
import shlex
from pathlib import Path
from datetime import datetime, timedelta
from typing import List, Dict, Optional, Tuple
from dataclasses import dataclass, field

# 证书解析依赖
CRYPTO_IMPORT_ERROR = ""
try:
    from cryptography import x509
    from cryptography.hazmat.primitives import hashes
    CRYPTO_AVAILABLE = True
except ImportError as exc:
    CRYPTO_AVAILABLE = False
    CRYPTO_IMPORT_ERROR = str(exc)


@dataclass
class CertificateInfo:
    """证书信息数据结构"""
    index: int = 0                    # 证书序号
    filename: str = ""                # 文件名（根证书使用）
    sha1: str = ""                    # SHA1指纹 (冒号分隔)
    sha256: str = ""                  # SHA256指纹 (冒号分隔)
    md5: str = ""                     # MD5指纹 (冒号分隔)
    issuer: str = ""                  # 颁发者
    subject: str = ""                 # 主题
    serial_number: str = ""           # 序列号
    not_before: datetime = None      # 生效时间
    not_after: datetime = None       # 过期时间
    signature_algorithm: str = ""     # 签名算法
    public_key_algorithm: str = ""   # 公钥算法
    public_key_size: int = 0         # 公钥位数
    raw_cert: bytes = None           # 原始证书数据

    @property
    def is_expired(self) -> bool:
        """是否已过期"""
        if self.not_after is None:
            return False
        return datetime.now() > self.not_after

    @property
    def is_expiring_soon(self, days: int = 30) -> bool:
        """是否即将过期（默认30天内）"""
        if self.not_after is None:
            return False
        return datetime.now() <= self.not_after <= datetime.now() + timedelta(days=days)

    @property
    def status_icon(self) -> str:
        """状态图标"""
        if self.is_expired:
            return "[错误]"
        if self.is_expiring_soon:
            return "警告:️"
        return "[OK]"

    @property
    def status_text(self) -> str:
        """状态文本"""
        if self.is_expired:
            return "已过期"
        if self.is_expiring_soon:
            return f"即将过期 ({(self.not_after - datetime.now()).days}天)"
        return "正常"


@dataclass
class APKCertInfo:
    """APK证书扫描结果"""
    apk_path: str = ""                # APK路径
    apk_name: str = ""                # APK文件名
    package_name: str = ""            # 包名（从AndroidManifest解析）
    version: str = ""                 # 版本号
    signing_scheme: str = ""         # 签名方案 V1/V2/V3/V4
    v1_present: bool = False
    v2_present: bool = False
    v3_present: bool = False
    v4_present: bool = False
    certificates: List[CertificateInfo] = field(default_factory=list)
    scan_time: datetime = None
    error: str = ""

    @property
    def primary_cert(self) -> Optional[CertificateInfo]:
        """主证书（第一个）"""
        return self.certificates[0] if self.certificates else None

    @property
    def cert_count(self) -> int:
        return len(self.certificates)

    @property
    def has_expired(self) -> bool:
        """是否有证书已过期"""
        return any(c.is_expired for c in self.certificates)

    @property
    def has_expiring_soon(self) -> bool:
        """是否有证书即将过期"""
        return any(c.is_expiring_soon for c in self.certificates)

    @property
    def overall_status_icon(self) -> str:
        """整体状态；无证书或解析错误不得显示为正常。"""
        if self.error or not self.certificates:
            return "[?]"
        if self.has_expired:
            return "[错误]"
        if self.has_expiring_soon:
            return "警告:️"
        return "[OK]"


@dataclass
class DeviceAppCertInfo:
    """设备应用证书信息"""
    app_name: str = ""                # 应用名称
    package_name: str = ""            # 包名
    version_name: str = ""            # 版本名
    version_code: str = ""            # 版本号
    app_type: str = ""                # SYSTEM / THIRD_PARTY
    apk_path: str = ""                # APK路径
    apk_cert_info: APKCertInfo = None # APK证书信息
    scan_time: datetime = None
    error: str = ""                   # 扫描错误信息

    @property
    def is_system_app(self) -> bool:
        return self.app_type == "SYSTEM"

    @property
    def status_icon(self) -> str:
        if self.error:
            return "[?]"
        if self.apk_cert_info:
            return self.apk_cert_info.overall_status_icon
        return "[?]"


class CertScanner:
    """APK证书扫描器"""

    # APK Signing Block 魔法数字
    APK_SIG_BLOCK_MAGIC = b"APK Sig Block 42"
    
    # V2/V3 ID常量
    APK_SIGNATURE_SCHEME_V2_BLOCK_ID = 0x7109871a
    APK_SIGNATURE_SCHEME_V3_BLOCK_ID = 0xf05368c0
    APK_SIGNATURE_SCHEME_V4_BLOCK_ID = 0x1b93ad10
    
    def __init__(self, work_dir: str = "./cert_work"):
        self.work_dir = Path(work_dir)
        self.work_dir.mkdir(parents=True, exist_ok=True)
        self._available = CRYPTO_AVAILABLE
        self.last_errors: List[str] = []

    def is_available(self) -> bool:
        return self._available

    def scan_apk(self, apk_path: str) -> APKCertInfo:
        """扫描单个APK证书"""
        apk_path = Path(apk_path)
        self.last_errors = []
        info = APKCertInfo(
            apk_path=str(apk_path),
            apk_name=apk_path.name,
            scan_time=datetime.now()
        )

        if not apk_path.exists():
            info.error = "文件不存在"
            return info

        try:
            # 1. 检测签名方案
            self._detect_signing_scheme(info)
            
            # 2. 提取V1证书
            if info.v1_present:
                self._extract_v1_certs(info)
            
            # 3. 提取V2/V3证书
            if info.v2_present or info.v3_present:
                self._extract_v2_v3_certs(info)
            
            # 4. 尝试解析包名和版本
            self._parse_apk_info(info)
            
        except Exception as e:
            info.error = f"解析异常: {str(e)}"

        return info

    def scan_apk_batch(self, apk_paths: List[str]) -> List[APKCertInfo]:
        """批量扫描APK"""
        results = []
        for path in apk_paths:
            info = self.scan_apk(path)
            results.append(info)
        return results

    def scan_directory(self, dir_path: str) -> List[APKCertInfo]:
        """扫描目录下所有APK"""
        dir_path = Path(dir_path)
        apk_files = list(dir_path.rglob("*.apk"))
        return self.scan_apk_batch([str(p) for p in apk_files])

    def compare_apks(self, apk1: APKCertInfo, apk2: APKCertInfo) -> Dict:
        """对比两个APK的证书"""
        result = {
            "same_signature": False,
            "same_issuer": False,
            "same_subject": False,
            "same_sha1": False,
            "same_sha256": False,
            "details": []
        }

        c1 = apk1.primary_cert
        c2 = apk2.primary_cert

        if not c1 or not c2:
            result["details"].append("[错误] 至少一个APK没有证书")
            return result

        result["same_sha1"] = c1.sha1 == c2.sha1
        result["same_sha256"] = c1.sha256 == c2.sha256
        result["same_issuer"] = c1.issuer == c2.issuer
        result["same_subject"] = c1.subject == c2.subject
        result["same_signature"] = result["same_sha1"] and result["same_sha256"]

        if result["same_signature"]:
            result["details"].append("[OK] 证书完全相同")
        else:
            result["details"].append("[错误] 证书不同")
            if not result["same_sha1"]:
                result["details"].append(f"  SHA1: {c1.sha1} vs {c2.sha1}")
            if not result["same_sha256"]:
                result["details"].append(f"  SHA256: {c1.sha256} vs {c2.sha256}")
            if not result["same_issuer"]:
                result["details"].append(f"  颁发者不同")

        return result

    # ────────────────────────────────────────
    # 内部解析方法
    # ────────────────────────────────────────

    def _detect_signing_scheme(self, info: APKCertInfo):
        """检测签名方案"""
        apk_path = Path(info.apk_path)
        
        with zipfile.ZipFile(apk_path, 'r') as zf:
            # 检测V1: 检查META-INF下的签名文件
            for name in zf.namelist():
                if name.startswith('META-INF/'):
                    if any(name.endswith(ext) for ext in ['.RSA', '.DSA', '.EC']):
                        info.v1_present = True
                        break
            
            # 检测V2/V3/V4: 检查APK Signing Block
            try:
                v2, v3, v4 = self._check_apk_signing_block(apk_path)
                info.v2_present = v2
                info.v3_present = v3
                info.v4_present = v4
            except Exception as exc:
                self.last_errors.append(f"APK Signing Block 解析失败: {exc}")
                info.error = self.last_errors[-1]

        # V4 签名保存在同名 .idsig 旁文件中，不属于 APK Signing Block。
        info.v4_present = Path(str(apk_path) + '.idsig').is_file()

        # 构建签名方案字符串
        schemes = []
        if info.v1_present:
            schemes.append("V1")
        if info.v2_present:
            schemes.append("V2")
        if info.v3_present:
            schemes.append("V3")
        if info.v4_present:
            schemes.append("V4")
        info.signing_scheme = "+".join(schemes) if schemes else "无签名"

    @staticmethod
    def _read_length_prefixed(data: bytes, offset: int, length_size: int = 4) -> Tuple[bytes, int]:
        """读取 APK 签名结构中的 little-endian 长度前缀字段。"""
        if offset < 0 or offset + length_size > len(data):
            raise ValueError('长度前缀越界')
        size = int.from_bytes(data[offset:offset + length_size], 'little')
        start = offset + length_size
        end = start + size
        if end > len(data):
            raise ValueError('字段长度越界')
        return data[start:end], end

    def _read_apk_signing_blocks(self, apk_path: Path) -> Dict[int, bytes]:
        """定位 EOCD 并完整解析 Signing Block 的全部 ID-Value 对。"""
        with apk_path.open('rb') as f:
            f.seek(0, 2)
            file_size = f.tell()
            if file_size < 22:
                return {}
            tail_size = min(file_size, 65535 + 22)
            f.seek(file_size - tail_size)
            tail = f.read(tail_size)

            eocd_pos = -1
            search_from = len(tail) - 22
            while search_from >= 0:
                candidate = tail.rfind(b'PK\x05\x06', 0, search_from + 4)
                if candidate < 0:
                    break
                comment_length = struct.unpack_from('<H', tail, candidate + 20)[0]
                if candidate + 22 + comment_length == len(tail):
                    eocd_pos = candidate
                    break
                search_from = candidate - 1
            if eocd_pos < 0:
                return {}

            cd_offset = struct.unpack_from('<I', tail, eocd_pos + 16)[0]
            if cd_offset < 32 or cd_offset > file_size:
                return {}
            f.seek(cd_offset - 24)
            footer = f.read(24)
            if len(footer) != 24 or footer[8:] != self.APK_SIG_BLOCK_MAGIC:
                return {}
            block_size = struct.unpack_from('<Q', footer, 0)[0]
            if block_size < 24 or block_size + 8 > cd_offset:
                raise ValueError('APK Signing Block 长度无效')
            block_start = cd_offset - block_size - 8
            f.seek(block_start)
            if struct.unpack('<Q', f.read(8))[0] != block_size:
                raise ValueError('APK Signing Block 首尾长度不一致')
            pair_data = f.read(block_size - 24)

        blocks: Dict[int, bytes] = {}
        pos = 0
        while pos < len(pair_data):
            if pos + 8 > len(pair_data):
                raise ValueError('ID-Value 长度字段不完整')
            pair_size = struct.unpack_from('<Q', pair_data, pos)[0]
            pair_end = pos + 8 + pair_size
            if pair_size < 4 or pair_end > len(pair_data):
                raise ValueError('ID-Value 对长度无效')
            block_id = struct.unpack_from('<I', pair_data, pos + 8)[0]
            blocks[block_id] = pair_data[pos + 12:pair_end]
            pos = pair_end
        return blocks

    def _check_apk_signing_block(self, apk_path: Path) -> Tuple[bool, bool, bool]:
        """检查 V2/V3；V4 由 scan_apk 在外部 .idsig 中检测。"""
        blocks = self._read_apk_signing_blocks(apk_path)
        return (self.APK_SIGNATURE_SCHEME_V2_BLOCK_ID in blocks,
                self.APK_SIGNATURE_SCHEME_V3_BLOCK_ID in blocks, False)

    def _extract_v1_certs(self, info: APKCertInfo):
        """提取V1签名证书"""
        apk_path = Path(info.apk_path)
        
        with zipfile.ZipFile(apk_path, 'r') as zf:
            for name in zf.namelist():
                if not name.startswith('META-INF/'):
                    continue
                if not any(name.endswith(ext) for ext in ['.RSA', '.DSA', '.EC']):
                    continue
                
                try:
                    cert_data = zf.read(name)
                    # 解析PKCS#7/CMS或X.509证书
                    cert = self._parse_certificate(cert_data)
                    if cert:
                        cert.index = len(info.certificates) + 1
                        info.certificates.append(cert)
                except Exception as exc:
                    self.last_errors.append(f"V1 证书 {name} 解析失败: {exc}")

    def _extract_v2_v3_certs(self, info: APKCertInfo):
        """解析 V2/V3 signer → signed data → certificates 中的 DER 证书。"""
        blocks = self._read_apk_signing_blocks(Path(info.apk_path))
        seen = {cert.sha256 for cert in info.certificates if cert.sha256}
        for block_id in (self.APK_SIGNATURE_SCHEME_V2_BLOCK_ID,
                         self.APK_SIGNATURE_SCHEME_V3_BLOCK_ID):
            value = blocks.get(block_id)
            if value is None:
                continue
            try:
                signers_data, _ = self._read_length_prefixed(value, 0)
                signer_pos = 0
                while signer_pos < len(signers_data):
                    signer, signer_pos = self._read_length_prefixed(signers_data, signer_pos)
                    signed_data, field_pos = self._read_length_prefixed(signer, 0)
                    _signatures, field_pos = self._read_length_prefixed(signer, field_pos)
                    _public_key, field_pos = self._read_length_prefixed(signer, field_pos)
                    _digests, signed_pos = self._read_length_prefixed(signed_data, 0)
                    certificates, signed_pos = self._read_length_prefixed(signed_data, signed_pos)
                    cert_pos = 0
                    while cert_pos < len(certificates):
                        cert_der, cert_pos = self._read_length_prefixed(certificates, cert_pos)
                        cert = self._parse_certificate(cert_der)
                        if cert and cert.sha256 not in seen:
                            cert.index = len(info.certificates) + 1
                            info.certificates.append(cert)
                            seen.add(cert.sha256)
            except Exception as exc:
                scheme = 'V2' if block_id == self.APK_SIGNATURE_SCHEME_V2_BLOCK_ID else 'V3'
                self.last_errors.append(f"{scheme} 证书解析失败: {exc}")

        if (info.v2_present or info.v3_present) and not info.certificates:
            info.error = 'V2/V3 签名存在，但证书提取失败；请查看扫描诊断。'

    def _parse_certificate(self, cert_data: bytes) -> Optional[CertificateInfo]:
        """解析X.509证书"""
        if not CRYPTO_AVAILABLE:
            return None
        
        try:
            # 尝试DER格式
            cert = x509.load_der_x509_certificate(cert_data)
        except Exception:
            try:
                # 尝试PEM格式
                cert = x509.load_pem_x509_certificate(cert_data)
            except Exception:
                # 尝试PKCS#7格式（需要提取证书）
                try:
                    from cryptography.hazmat.primitives.serialization import pkcs7
                    # 尝试解析PKCS7
                    p7 = pkcs7.load_der_pkcs7_certificates(cert_data)
                    if p7:
                        cert = p7[0]
                    else:
                        return None
                except Exception:
                    return None
        
        # 提取证书信息
        info = CertificateInfo()
        
        # 指纹
        info.sha1 = ":".join(f"{b:02X}" for b in cert.fingerprint(hashes.SHA1()))
        info.sha256 = ":".join(f"{b:02X}" for b in cert.fingerprint(hashes.SHA256()))
        info.md5 = ":".join(f"{b:02X}" for b in cert.fingerprint(hashes.MD5()))
        
        # 颁发者和主题
        info.issuer = cert.issuer.rfc4514_string() if cert.issuer else ""
        info.subject = cert.subject.rfc4514_string() if cert.subject else ""
        
        # 序列号
        info.serial_number = str(cert.serial_number)
        
        # 有效期
        info.not_before = cert.not_valid_before
        info.not_after = cert.not_valid_after
        
        # 签名算法
        try:
            info.signature_algorithm = cert.signature_algorithm_oid._name
        except:
            info.signature_algorithm = "Unknown"
        
        # 公钥信息
        try:
            pub_key = cert.public_key()
            if hasattr(pub_key, 'key_size'):
                info.public_key_size = pub_key.key_size
            # 检测公钥算法
            key_type = pub_key.__class__.__name__
            if 'RSA' in key_type:
                info.public_key_algorithm = f"RSA-{info.public_key_size}"
            elif 'EC' in key_type or 'EllipticCurve' in key_type:
                info.public_key_algorithm = f"EC-{info.public_key_size}"
            elif 'DSA' in key_type:
                info.public_key_algorithm = f"DSA-{info.public_key_size}"
            else:
                info.public_key_algorithm = key_type
        except:
            info.public_key_algorithm = "Unknown"
        
        info.raw_cert = cert_data
        return info

    def _parse_apk_info(self, info: APKCertInfo):
        """解析APK基本信息（包名、版本）"""
        try:
            apk_path = Path(info.apk_path)
            with zipfile.ZipFile(apk_path, 'r') as zf:
                # 解析AndroidManifest.xml（简化版）
                # 实际实现需要使用AXML解析器，这里暂用文件名
                if 'AndroidManifest.xml' in zf.namelist():
                    info.package_name = "(需AXML解析)"
        except Exception:
            pass

    # ────────────────────────────────────────
    # 导出功能
    # ────────────────────────────────────────

    def export_to_csv(self, results: List[APKCertInfo], output_path: str):
        """导出CSV"""
        import csv
        with open(output_path, 'w', newline='', encoding='utf-8-sig') as f:
            writer = csv.writer(f)
            writer.writerow([
                'APK文件', '包名', '版本', '签名方案', '证书数量',
                'SHA1', 'SHA256', '颁发者', '有效期至', '公钥算法', '状态'
            ])
            for info in results:
                cert = info.primary_cert
                if cert:
                    writer.writerow([
                        info.apk_name,
                        info.package_name or "",
                        info.version or "",
                        info.signing_scheme,
                        info.cert_count,
                        cert.sha1,
                        cert.sha256,
                        cert.issuer,
                        cert.not_after.strftime("%Y-%m-%d") if cert.not_after else "",
                        cert.public_key_algorithm,
                        cert.status_text
                    ])
                else:
                    writer.writerow([
                        info.apk_name, "", "", info.signing_scheme,
                        0, "", "", "", "", "", "无证书"
                    ])

    def export_to_txt(self, results: List[APKCertInfo], output_path: str):
        """导出文本报告"""
        with open(output_path, 'w', encoding='utf-8') as f:
            f.write("=" * 60 + "\n")
            f.write("APK 证书扫描报告\n")
            f.write(f"生成时间: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n")
            f.write("=" * 60 + "\n\n")
            
            for info in results:
                f.write(f"\n{'─' * 60}\n")
                f.write(f"APK: {info.apk_name}\n")
                f.write(f"签名方案: {info.signing_scheme}\n")
                f.write(f"证书数量: {info.cert_count}\n")
                
                for cert in info.certificates:
                    f.write(f"\n  [证书 #{cert.index}]\n")
                    f.write(f"  SHA1: {cert.sha1}\n")
                    f.write(f"  SHA256: {cert.sha256}\n")
                    f.write(f"  颁发者: {cert.issuer}\n")
                    f.write(f"  主题: {cert.subject}\n")
                    f.write(f"  有效期: {cert.not_before.strftime('%Y-%m-%d') if cert.not_before else '?'} ~ {cert.not_after.strftime('%Y-%m-%d') if cert.not_after else '?'}\n")
                    f.write(f"  状态: {cert.status_text}\n")
                    f.write(f"  公钥算法: {cert.public_key_algorithm}\n")
                
                if info.error:
                    f.write(f"  警告:️ 错误: {info.error}\n")

    def export_to_json(self, results: List[APKCertInfo], output_path: str):
        """导出JSON"""
        import json
        data = []
        for info in results:
            data.append({
                "apk_name": info.apk_name,
                "apk_path": info.apk_path,
                "package_name": info.package_name,
                "version": info.version,
                "signing_scheme": info.signing_scheme,
                "cert_count": info.cert_count,
                "certificates": [
                    {
                        "sha1": c.sha1,
                        "sha256": c.sha256,
                        "md5": c.md5,
                        "issuer": c.issuer,
                        "subject": c.subject,
                        "serial_number": c.serial_number,
                        "not_before": c.not_before.isoformat() if c.not_before else None,
                        "not_after": c.not_after.isoformat() if c.not_after else None,
                        "status": c.status_text,
                        "public_key_algorithm": c.public_key_algorithm
                    }
                    for c in info.certificates
                ],
                "error": info.error
            })
        with open(output_path, 'w', encoding='utf-8') as f:
            json.dump(data, f, ensure_ascii=False, indent=2)


# ────────────────────────────────────────
# 设备证书扫描（ADB相关）
# ────────────────────────────────────────

class RootCertScanner:
    """车机根证书扫描器（系统CA证书）"""
    
    # 证书文件扩展名
    CERT_EXTENSIONS = ['.0', '.pem', '.crt']
    
    def __init__(self, adb_manager, work_dir: str = "./cert_work"):
        self.adb_manager = adb_manager
        self.work_dir = Path(work_dir)
        self.work_dir.mkdir(parents=True, exist_ok=True)
        self._available = CRYPTO_AVAILABLE
        self.last_errors: List[str] = []
    
    def is_available(self) -> bool:
        return self._available
    
    def list_root_certs(self) -> List[CertificateInfo]:
        """列出设备上所有根证书（从根目录递归搜索）"""
        if not self.adb_manager or not self.adb_manager.selected_device:
            raise RuntimeError("ADB设备未连接")
        
        self.last_errors = []
        # 从根目录递归搜索证书文件
        all_cert_files = self._find_cert_files_from_root()
        
        if not all_cert_files:
            return []
        
        # 去重
        seen = set()
        unique_files = []
        for filepath in all_cert_files:
            if filepath not in seen:
                seen.add(filepath)
                unique_files.append(filepath)
        
        results = []
        temp_dir = self.work_dir / "root_certs"
        temp_dir.mkdir(parents=True, exist_ok=True)
        
        for remote_path in unique_files:
            try:
                # 提取到本地临时目录
                filename = Path(remote_path).name
                path_hash = hashlib.sha256(remote_path.encode('utf-8')).hexdigest()[:12]
                local_path = temp_dir / f"{path_hash}_{filename}"
                
                # 尝试使用 adb pull 提取
                rc, stdout, stderr = self.adb_manager._run(['pull', remote_path, str(local_path)])
                
                if rc != 0 or not local_path.exists():
                    # exec-out + bytes 保持 DER 原始字节，禁止 UTF-8 替换转码。
                    quoted_path = shlex.quote(remote_path)
                    rc, cert_bytes, stderr_bytes = self.adb_manager._run_bytes(
                        ['exec-out', f'su -c \"cat {quoted_path}\"'])
                    if rc != 0 or not cert_bytes:
                        self.last_errors.append(
                            f"证书提取失败 {remote_path}: {stderr_bytes.decode('utf-8', errors='replace')}")
                        continue
                    local_path.write_bytes(cert_bytes)
                
                # 解析本地证书文件
                cert_info = self._parse_cert_file(local_path, filename)
                if not cert_info:
                    self.last_errors.append(f'证书格式无法解析: {remote_path}')
                if cert_info:
                    cert_info.filename = f"{remote_path} ({filename})"
                    results.append(cert_info)
                    
            except Exception as exc:
                self.last_errors.append(f"证书扫描失败 {remote_path}: {exc}")
                continue
        
        return results
    
    def _find_cert_files_from_root(self) -> List[str]:
        """扫描 Android 实际证书目录；单目录权限失败不丢弃其他结果。"""
        search_paths = [
            '/system/etc/security/cacerts',
            '/apex/com.android.conscrypt/cacerts',
            '/vendor/etc/security/cacerts',
            '/product/etc/security/cacerts',
            '/data/misc/keychain/cacerts-added',
            '/etc/security/cacerts',
        ]
        all_files = []
        for search_path in search_paths:
            try:
                all_files.extend(self._run_find(search_path))
            except Exception as exc:
                self.last_errors.append(f'目录搜索失败 {search_path}: {exc}')

        # 常见目录完全无结果时才全盘兜底，避免每次扫描都遍历整个根分区。
        if not all_files:
            all_files.extend(self._run_find('/'))
        return list(dict.fromkeys(all_files))

    def _run_find(self, search_path: str) -> List[str]:
        """执行 find；保留权限错误发生前已经输出到 stdout 的有效路径。"""
        if not hasattr(self.adb_manager, '_run'):
            return []
        quoted_path = shlex.quote(search_path)
        find_cmd = (f'find {quoted_path} -type f '
                    r'\( -name "*.0" -o -name "*.pem" -o -name "*.crt" \) 2>/dev/null')
        rc, stdout, stderr = self.adb_manager._run(['shell', find_cmd])
        files = [line.strip() for line in stdout.splitlines()
                 if line.strip().lower().endswith(('.0', '.pem', '.crt'))]
        if rc != 0:
            detail = (stderr or '').strip()
            if detail:
                self.last_errors.append(f'目录搜索返回 {rc}: {search_path}: {detail}')
        return files

    def _parse_cert_file(self, local_path: Path, filename: str) -> Optional[CertificateInfo]:
        """解析本地证书文件"""
        if not CRYPTO_AVAILABLE:
            return None
        
        try:
            cert_data = local_path.read_bytes()
        except Exception:
            return None
        
        # 解析PEM证书
        try:
            cert = x509.load_pem_x509_certificate(cert_data)
        except Exception:
            # 尝试DER格式
            try:
                cert = x509.load_der_x509_certificate(cert_data)
            except Exception:
                return None
        
        # 提取信息
        info = CertificateInfo()
        info.filename = filename
        info.index = 0
        info.sha1 = ":".join(f"{b:02X}" for b in cert.fingerprint(hashes.SHA1()))
        info.sha256 = ":".join(f"{b:02X}" for b in cert.fingerprint(hashes.SHA256()))
        info.md5 = ":".join(f"{b:02X}" for b in cert.fingerprint(hashes.MD5()))
        info.issuer = cert.issuer.rfc4514_string() if cert.issuer else ""
        info.subject = cert.subject.rfc4514_string() if cert.subject else ""
        info.serial_number = str(cert.serial_number)
        info.not_before = cert.not_valid_before
        info.not_after = cert.not_valid_after
        try:
            info.signature_algorithm = cert.signature_algorithm_oid._name
        except:
            info.signature_algorithm = "Unknown"
        
        try:
            pub_key = cert.public_key()
            if hasattr(pub_key, 'key_size'):
                info.public_key_size = pub_key.key_size
            key_type = pub_key.__class__.__name__
            if 'RSA' in key_type:
                info.public_key_algorithm = f"RSA-{info.public_key_size}"
            elif 'EC' in key_type or 'EllipticCurve' in key_type:
                info.public_key_algorithm = f"EC-{info.public_key_size}"
            elif 'DSA' in key_type:
                info.public_key_algorithm = f"DSA-{info.public_key_size}"
            else:
                info.public_key_algorithm = key_type
        except:
            info.public_key_algorithm = "Unknown"
        
        info.raw_cert = cert_data
        return info


if __name__ == "__main__":
    # 测试代码
    import sys
    if len(sys.argv) > 1:
        scanner = CertScanner()
        if not scanner.is_available():
            print("[错误] 需要安装 cryptography 库: pip install cryptography")
            sys.exit(1)
        
        apk_path = sys.argv[1]
        print(f"扫描: {apk_path}\n")
        
        info = scanner.scan_apk(apk_path)
        print(f"APK: {info.apk_name}")
        print(f"签名方案: {info.signing_scheme}")
        print(f"证书数量: {info.cert_count}")
        print()
        
        for cert in info.certificates:
            print(f"[证书 #{cert.index}]")
            print(f"  SHA1: {cert.sha1}")
            print(f"  SHA256: {cert.sha256}")
            print(f"  颁发者: {cert.issuer}")
            print(f"  有效期: {cert.not_before} ~ {cert.not_after}")
            print(f"  状态: {cert.status_text}")
            print(f"  公钥算法: {cert.public_key_algorithm}")
            print()
    else:
        print("Usage: python cert_scanner.py <apk_path>")
