"""forge 標準路徑查找（由 forge 管理，請勿手改；forge migrate --update-scripts/--clean 會更新）

開發與安裝兩種環境使用同一套程式碼定位 conf/ 與 data/：

    環境   定位依據（由本檔所在目錄往上找）     conf_dir()            data_dir()
    安裝   .forge-install（install 腳本寫入）   <LIB_DIR>/conf        <LIB_DIR>/data
    開發   .forge-version（專案根目錄）          <專案根目錄>/conf     <專案根目錄>/data

安裝標記內若有 CONF_DIR／DATA_DIR／LOG_DIR，以標記內容為準（api 類型遠端安裝時
conf 與 data 位於不同目錄）。

用法：
    from forge_paths import conf_path, data_path
    cfg = conf_path("engine_service.json")
"""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path

INSTALL_MARKER = ".forge-install"
DEV_MARKER = ".forge-version"


def _read_marker(path: Path) -> dict[str, str]:
    result: dict[str, str] = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, val = line.split("=", 1)
        result[key.strip()] = val.strip()
    return result


@lru_cache(maxsize=1)
def _locate() -> tuple[str, Path, dict[str, str]]:
    here = Path(__file__).resolve().parent
    for d in (here, *here.parents):
        marker = d / INSTALL_MARKER
        if marker.is_file():
            return "install", d, _read_marker(marker)
        if (d / DEV_MARKER).is_file():
            return "dev", d, {}
    raise RuntimeError(
        f"forge_paths：找不到 {INSTALL_MARKER} 或 {DEV_MARKER}（起點：{here}）"
    )


def mode() -> str:
    """'install' 或 'dev'"""
    return _locate()[0]


def base_dir() -> Path:
    """安裝根目錄（LIB_DIR）或專案根目錄"""
    return _locate()[1]


def _dir(key: str, default_name: str) -> Path:
    _, base, marker = _locate()
    value = marker.get(key)
    return Path(value) if value else base / default_name


def conf_dir() -> Path:
    return _dir("CONF_DIR", "conf")


def data_dir() -> Path:
    return _dir("DATA_DIR", "data")


def log_dir() -> Path:
    return _dir("LOG_DIR", "logs")


def conf_path(*parts: str) -> Path:
    return conf_dir().joinpath(*parts)


def data_path(*parts: str) -> Path:
    return data_dir().joinpath(*parts)
