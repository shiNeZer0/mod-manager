"""数据模型定义"""

from dataclasses import dataclass, field


def parse_dependency_key(key: str):
    """解析依赖键 'author.package.version' → (author, package, version_spec)。容忍包名含点。"""
    k = key.strip()
    if not k:
        return "", "", ""
    # 版本号是最后一段（latest 或数字），作者 + 包名是前面部分
    parts = k.rsplit(".", 1)
    if len(parts) == 2:
        head, version_spec = parts
    else:
        head, version_spec = k, "latest"
    # head 里第一个点是作者分隔，其余是包名
    if "." in head:
        author, package = head.split(".", 1)
    else:
        author, package = "", head
    return author, package, version_spec


def parse_version_from_name(file_stem: str) -> str:
    """文件 'creator.package.version' → 版本段（末段）。"""
    parts = file_stem.split(".")
    return parts[-1] if len(parts) > 1 else ""


def parse_creator_package_from_name(file_stem: str) -> tuple[str, str]:
    parts = file_stem.split(".")
    if len(parts) < 2:
        return "", file_stem
    return parts[0], ".".join(parts[1:-1])


@dataclass
class Dependency:
    key: str
    author: str
    package: str
    version_spec: str
    license: str | None = None
    nested: list["Dependency"] = field(default_factory=list)


@dataclass
class ModInfo:
    file_path: str
    file_name: str
    size_bytes: int
    mtime: float
    creator: str = ""
    package: str = ""
    version: str | None = None
    version_from_name: str = ""
    license_type: str | None = None
    description: str | None = None
    deps: list[Dependency] = field(default_factory=list)
    content_list: list[str] = field(default_factory=list)
    vam_version: str | None = None
    has_meta: bool = False
    parse_ok: bool = True
    error: str | None = None
    internal_preview: str | None = None
    external_preview: str | None = None
    hash_md5: str = ""

    @property
    def display_name(self) -> str:
        return f"{self.creator}.{self.package}" if self.creator else self.package or self.file_name