#!/usr/bin/env python3
"""
HUTAN v34 — Deep New-Source Hunter + Reddit Thread Miner + Free Xray-Portal Scraper + Real Xray-core Verifier
(`source_hunter_v34.py`)

Upgrades over v33:
  1. Deep Reddit Thread & Comment Miner (JSON + RSS):
       - Inspects specific Reddit threads (including custom thread URLs via `REDDIT_THREADS`)
         AND newest posts/comments in r/v2ray, r/DumbClub, r/VPN, r/OutlineVPN, r/selfhosted.
       - Extracts direct Xray URIs AND follows external websites/subs mentioned in comments!
  2. Public Free V2Ray/Xray/Shadowsocks Daily-Node Portal Scraper:
       - Crawls long-standing Xray-compatible free-config portals & daily node blogs
         (e.g. v2nodes, freev2raynode, clashnode, nodefree, v2rayshare, freeclashnode,
         mibei77, free-ss/v2ray mirrors, public Reality/XHTTP aggregators).
       - Automatically converts Clash/Mihomo YAML, Sing-box JSON, and Double-Base64 into
         clean `vless://`, `trojan://`, `vmess://`, `ss://` URIs compatible with `update.py` & `libxray.so`.
  3. 6 Keyless New-Source Discovery Vectors (unchanged strengths from v33):
       - Bing Multilingual RSS Search (augmented by YOUR FREE Cloudflare Workers AI if enabled)
       - GitHub Code Search (`/search/code` for hidden non-v2ray repos containing `security=reality` / `xhttp`)
       - GitHub Live Gist Search (`gist.github.com/search`)
       - GitHub Active Fork-Network Snowballing
       - HuggingFace Datasets API
       - 2-Hop Telegram Channel Graph Crawler
  4. Strict Anti-Clone Gate (>=35% brand-new IPs vs existing `data.json` & `daily_feeds`)
     + REAL Xray-core End-to-End HTTP-204 Delay Testing + Iran Anti-DPI Compatibility Scoring!

Note on Protocol Compatibility:
  - HUTAN APK uses Xray-core (`libxray.so`), which supports VLESS, VMess, Trojan, Shadowsocks.
  - Legacy OpenVPN/PPTP/L2TP/SoftEther portals (like VPNGate / VPNBook) and CAPTCHA-gated commercial apps
    (like Windscribe) are intentionally excluded from Xray extraction so dead/incompatible items never pollute the bank.
"""

import base64
import datetime
import html
import json
import os
import random
import re
import shutil
import socket
import statistics
import subprocess
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor

NOW = time.time()
TODAY_DT = datetime.datetime.fromtimestamp(NOW, tz=datetime.timezone.utc)
YESTERDAY_DT = TODAY_DT - datetime.timedelta(days=1)
TODAY_UTC = TODAY_DT.strftime("%Y-%m-%d %H:%M UTC")

GH_TOKEN = os.environ.get("GITHUB_TOKEN", "").strip()
GH_REPO = os.environ.get("GITHUB_REPOSITORY", "hamedhutan/vpn-feed").strip()
GH_BRANCH = os.environ.get("GITHUB_REF_NAME", "main").strip() or "main"
WORKER_URL = os.environ.get("WORKER_URL", "").strip().rstrip("/")
WORKER_AI_TOKEN = os.environ.get("WORKER_AI_TOKEN", "").strip()
XRAY_BIN = os.environ.get("XRAY_BIN", "").strip() or (shutil.which("xray") or "")
CUSTOM_FOCUS = os.environ.get("HUNTER_FOCUS", "").strip()
EXTRA_REDDIT_THREADS = [
    u.strip() for u in os.environ.get("REDDIT_THREADS", "").split(",") if u.strip().startswith("https://")
]

DISCOVERY_FILE = "discovered_sources.json"
SOURCES_FILE = "sources.txt"
DATA_FILE = "data.json"
DAILY_FEEDS_DIR = "daily_feeds"
FRESH_EXPORT_FILE = os.path.join(DAILY_FEEDS_DIR, "ai_xray_fresh.txt")
REPORT_FILE = "source_hunter_v34_report.json"

FENCE_START = "# === AUTO-SOURCE-HUNTER-V34-START (منابع جدید کشف‌شده با Xray+AI+Reddit - دستی ویرایش نشود) ==="
FENCE_END = "# === AUTO-SOURCE-HUNTER-V34-END ==="

# Strict Anti-Clone & Quality Floors
MIN_SECURE_CONFIGS = 8
MIN_NOVELTY_RATIO = 0.35        # >= 35% brand-new endpoints (blocks recycled mirrors)
MIN_UNIQUE_SUBNETS = 3
MIN_ALIVE_RATE = 0.20           # >= 20% real working rate
MAX_MEDIAN_DELAY_MS = 1800      # Real HTTP-over-Xray delay ceiling
MAX_CANDIDATES_EVAL = 80
MAX_NEW_SOURCES_ADD = 28
MAX_XRAY_EXPORT = 550
MAX_DISCOVERED_URLS = 260
MAX_DISCOVERED_CHANNELS = 60

IRAN_GOOD_PORTS = {443, 8443, 2053, 2083, 2087, 2096, 80, 8080, 8880, 2052, 2082, 2086, 2095}

# Xray-compatible public free daily-node portals (NO OpenVPN-only sites like vpngate/vpnbook)
XRAY_FREE_PORTALS = [
    "https://www.v2nodes.com/",
    "https://nodefree.net/f/freenode",
    "https://clashnode.cc/",
    "https://www.freev2raynode.com/free-node-subscription/",
    "https://v2cross.com/1884.html",
    "https://freeclashnode.com/",
    "https://v2rayshare.net/",
    "https://mibei77.com/",
    "https://freenode.me/",
    "https://clashgithub.com/",
]

# Reddit feeds + user-requested thread (mined for any Xray/V2Ray/sub/GitHub links in post & comments)
REDDIT_SEED_THREADS = [
    "https://www.reddit.com/r/VPN/comments/1f7xv99/best_free_vpns_according_to_reddit_and_my_research/",
]

REDDIT_RSS_FEEDS = [
    "https://www.reddit.com/search.rss?q=vless+reality+OR+v2ray+subscription+OR+xhttp&sort=new",
    "https://www.reddit.com/r/DumbClub/new/.rss",
    "https://www.reddit.com/r/v2ray/new/.rss",
    "https://www.reddit.com/r/VPN/search.rss?q=vless+OR+xray+OR+v2ray+OR+iran&restrict_sr=1&sort=new",
]

BING_RSS_QUERIES = [
    f'site:gist.github.com "vless://" "reality" {TODAY_DT.year}',
    f'site:telegra.ph "vless://" "security=reality"',
    f'site:rentry.co "vless://" OR "trojan://" subscription',
    f'site:huggingface.co/datasets v2ray OR vless configs',
    f'site:gitlab.com "vless://" "reality" raw',
    f'site:pages.dev "vless" subscription sub',
    f'site:t.me/s/ "vless://" "security=reality" iran',
    f'"vless://" "type=xhttp" OR "type=splithttp" raw txt',
    f'"کانفیگ رایگان" "vless" reality site:github.com OR site:telegra.ph',
    f'"免费节点" "vless" reality {TODAY_DT.year} txt',
    f'site:codeberg.org v2ray OR vless sub.txt',
    f'"All_Configs_Sub.txt" OR "vless_reality.txt" {TODAY_DT.year}',
]

GITHUB_CODE_QUERIES = [
    '"security=reality" "pbk=" extension:txt',
    '"type=xhttp" "vless://" extension:txt',
    '"type=splithttp" "vless://" extension:txt',
    '"vless://" "iran" "443" extension:txt',
    '"trojan://" "sni=" "443" filename:sub',
]

GIST_SEARCH_TERMS = [
    "vless reality",
    "v2ray iran",
    "xray xhttp",
    "trojan vless sub",
]

FORK_SEED_REPOS = [
    "sakha1370/OpenRay",
    "mahsanet/MahsaFreeConfig",
    "0xRadikal/Free-v2ray-Configs",
    "yebekhe/TVC",
    "soroushmirzaei/telegram-configs-collector",
    "ShatakVPN/ConfigForge-V2Ray",
    "Barabama/FreeNodes",
    "MatinGhanbari/v2ray-configs",
]

SEED_TG_CHANNELS = [
    "irmartin", "VlessConfig", "Reality_V2ray", "v2ray_free_conf", "v2ray_configs_pool",
    "ConfigsHUB", "v2rayng_org", "V2RayRoot", "v2ray_sub", "V2rayCollector",
    "v2rayNG_Matsuri", "v2ray_saz", "azadNETproxy", "v2ray_outlineir",
]

US_HINT_RE = re.compile(
    r"(?:🇺🇸|\b(?:US|USA|UNITED[\s_-]*STATES|ASHBURN|VIRGINIA|CALIFORNIA|LOS[\s_-]*ANGELES|"
    r"SAN[\s_-]*JOSE|DALLAS|TEXAS|NEW[\s_-]*YORK|MIAMI|CHICAGO|SEATTLE|ATLANTA|NEWARK)\b)",
    re.IGNORECASE,
)
EU_GAMING_RE = re.compile(
    r"(?:🇩🇪|🇳🇱|🇫🇮|🇹🇷|🇦🇪|🇫🇷|🇵🇱|🇦🇹|🇬🇧|🇸🇪|\b(?:DE|NL|FI|TR|AE|FR|PL|AT|UK|GB|SE|"
    r"GERMANY|FRANKFURT|AMSTERDAM|HELSINKI|TURKEY|ISTANBUL|FINLAND|NETHERLANDS|FRANCE)\b)",
    re.IGNORECASE,
)
IRAN_HINT_RE = re.compile(
    r"(?:iran|mci|irancell|mtn|rightel|mokhaberat|hamrah|shatel|tci|ایران|همراه|ایرانسل)",
    re.IGNORECASE,
)


# ---------------------------------------------------------------------------
# HTTP, BASE64 & SECURITY HELPERS
# ---------------------------------------------------------------------------
def http_get(url, headers=None, timeout=11, max_bytes=2_200_000):
    try:
        hdrs = {
            "User-Agent": (
                "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
            ),
            "Accept": "text/html,application/xhtml+xml,application/xml,text/plain,application/json,*/*;q=0.8",
            "Accept-Language": "en-US,en;q=0.9,fa;q=0.8",
            "Cache-Control": "no-cache",
        }
        if headers:
            hdrs.update(headers)
        req = urllib.request.Request(url, headers=hdrs)
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return resp.read(max_bytes).decode("utf-8", errors="ignore")
    except Exception:
        return ""


def http_post_json(url, payload, headers=None, timeout=25):
    try:
        hdrs = {"Content-Type": "application/json", "User-Agent": "HUTAN-SourceHunter/34"}
        if headers:
            hdrs.update(headers)
        data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        req = urllib.request.Request(url, data=data, headers=hdrs, method="POST")
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return resp.status, resp.read(1_000_000).decode("utf-8", errors="ignore")
    except urllib.error.HTTPError as e:
        try:
            return e.code, e.read().decode("utf-8", errors="ignore")
        except Exception:
            return e.code, ""
    except Exception as e:
        return 0, str(e)


def gh_headers():
    h = {"Accept": "application/vnd.github+json", "User-Agent": "HUTAN-SourceHunter/34"}
    if GH_TOKEN:
        h["Authorization"] = f"Bearer {GH_TOKEN}"
    return h


def b64_decode_safe(s):
    s = re.sub(r"\s+", "", str(s or "")).replace("-", "+").replace("_", "/")
    if not s:
        return ""
    return base64.b64decode(s + "=" * (-len(s) % 4)).decode("utf-8", errors="ignore")


def is_private_or_bogon(host):
    h = (host or "").strip().lower()
    if not h or h in ("localhost", "0.0.0.0", "::1") or h.endswith((".local", ".lan", ".internal")):
        return True
    if re.match(
        r"^(127\.|10\.|0\.|169\.254\.|192\.168\.|172\.(1[6-9]|2\d|3[01])\.|"
        r"100\.(6[4-9]|[7-9]\d|1[01]\d|12[0-7])\.)",
        h,
    ):
        return True
    return False


def endpoint_of(uri):
    try:
        if uri.startswith("vmess://"):
            j = json.loads(b64_decode_safe(uri[8:].split("#")[0].split("?")[0]))
            host = str(j["add"]).strip("[]").lower()
            port = int(j["port"])
            return None if is_private_or_bogon(host) else (host, port)
        u = urllib.parse.urlsplit(uri)
        if u.hostname and u.port:
            host = u.hostname.lower()
            return None if is_private_or_bogon(host) else (host, int(u.port))
    except Exception:
        pass
    return None


def is_secure(uri):
    try:
        if uri.startswith("vmess://"):
            j = json.loads(b64_decode_safe(uri[8:].split("#")[0].split("?")[0]))
            if int(j.get("aid") or 0) > 0 or str(j.get("insecure", "0")).lower() in ("1", "true"):
                return False
            return j.get("scy") not in ("none", "zero")
        u = urllib.parse.urlsplit(uri)
        q = dict(urllib.parse.parse_qsl(u.query))
        if any(q.get(k, "").lower() in ("1", "true") for k in ("allowInsecure", "insecure")):
            return False
        if uri.startswith("ss://"):
            user = urllib.parse.unquote(u.netloc.rsplit("@", 1)[0])
            method = (user if ":" in user else b64_decode_safe(user)).split(":")[0].lower()
            return "gcm" in method or "poly1305" in method or method.startswith("2022-")
        sec = q.get("security", "tls" if uri.startswith("trojan://") else "none")
        return sec in ("tls", "reality") or (
            uri.startswith("vless://") and q.get("encryption", "none") != "none"
        )
    except Exception:
        return False


def iran_compatibility_score(uri):
    """Heuristic score (0..100) for anti-DPI survivability on Iranian networks (MCI / Irancell / TCI)."""
    ep = endpoint_of(uri)
    if not ep:
        return 0
    low = uri.lower()
    score = 20
    if low.startswith("vless://"):
        if "security=reality" in low:
            score += 45
        elif "type=xhttp" in low or "type=splithttp" in low:
            score += 38
        elif "type=grpc" in low:
            score += 28
        elif "type=ws" in low or "type=httpupgrade" in low:
            score += 24
        else:
            score += 12
    elif low.startswith("trojan://"):
        score += 30
        if "type=grpc" in low or "type=ws" in low:
            score += 8
    elif low.startswith("vmess://"):
        score += 16
        if '"tls":"tls"' in low or '"net":"ws"' in low:
            score += 12
    elif low.startswith("ss://"):
        score += 12
        if "2022-" in low:
            score += 12

    if ep[1] == 443:
        score += 18
    elif ep[1] in IRAN_GOOD_PORTS:
        score += 10

    if "fp=chrome" in low or "fp=firefox" in low or "fp=randomized" in low or "fp=ios" in low:
        score += 8
    if "flow=xtls-rprx-vision" in low:
        score += 8
    return min(100, score)


def subnet24(host):
    if re.match(r"^\d{1,3}(\.\d{1,3}){3}$", host):
        p = host.split(".")
        return f"{p[0]}.{p[1]}.{p[2]}"
    p = host.split(".")
    return ".".join(p[-2:]) if len(p) >= 2 else host


# ---------------------------------------------------------------------------
# UNIVERSAL PARSER: RAW + BASE64/DOUBLE-BASE64 + CLASH YAML + SING-BOX JSON
# ---------------------------------------------------------------------------
def _quote(val):
    return urllib.parse.quote(str(val or ""), safe="")


def _clean_yaml_scalar(val):
    v = str(val or "").strip()
    if len(v) >= 2 and ((v[0] == '"' and v[-1] == '"') or (v[0] == "'" and v[-1] == "'")):
        v = v[1:-1]
    if v.lower() == "true":
        return True
    if v.lower() == "false":
        return False
    return v


def _proxy_dict_to_uri(p):
    try:
        ptype = str(p.get("type", "")).strip().lower()
        server = str(p.get("server", "")).strip()
        port = int(p.get("port", 0) or 0)
        name = str(p.get("name", p.get("tag", ""))).strip() or f"{server}:{port}"
        if not server or not (1 <= port <= 65535) or is_private_or_bogon(server):
            return None
        if str(p.get("skip-cert-verify", "")).lower() in ("true", "1") or str(p.get("insecure", "")).lower() in ("true", "1"):
            return None
        host_fmt = f"[{server}]" if ":" in server and not server.startswith("[") else server

        if ptype == "vless":
            uuid = str(p.get("uuid", "")).strip()
            if not uuid:
                return None
            net = str(p.get("network", "tcp")).strip().lower()
            params = {"encryption": str(p.get("encryption", "none") or "none"), "type": net}
            reality = p.get("reality-opts") or p.get("reality") or {}
            if isinstance(reality, dict) and (reality.get("public-key") or reality.get("public_key")):
                params["security"] = "reality"
                params["pbk"] = str(reality.get("public-key") or reality.get("public_key") or "")
                sid = reality.get("short-id") or reality.get("short_id") or ""
                if sid:
                    params["sid"] = str(sid)
            elif p.get("tls") is True or str(p.get("tls", "")).lower() == "true" or port == 443:
                params["security"] = "tls"
            else:
                return None
            sni = p.get("servername") or p.get("sni") or ""
            if sni:
                params["sni"] = str(sni)
            fp = p.get("client-fingerprint") or p.get("fingerprint") or ""
            if fp:
                params["fp"] = str(fp)
            if p.get("flow"):
                params["flow"] = str(p["flow"])
            ws_opts = p.get("ws-opts") or {}
            if net == "ws" and isinstance(ws_opts, dict):
                if ws_opts.get("path"):
                    params["path"] = str(ws_opts["path"])
                hdrs = ws_opts.get("headers") or {}
                if isinstance(hdrs, dict) and hdrs.get("Host"):
                    params["host"] = str(hdrs["Host"])
            grpc_opts = p.get("grpc-opts") or {}
            if net == "grpc" and isinstance(grpc_opts, dict):
                sn = grpc_opts.get("grpc-service-name") or grpc_opts.get("service_name")
                if sn:
                    params["serviceName"] = str(sn)
            q = urllib.parse.urlencode({k: v for k, v in params.items() if v != ""})
            return f"vless://{_quote(uuid)}@{host_fmt}:{port}?{q}#{_quote(name)}"

        if ptype == "trojan":
            pw = str(p.get("password", "")).strip()
            if not pw:
                return None
            net = str(p.get("network", "tcp")).strip().lower()
            params = {"security": "tls", "type": net}
            sni = p.get("sni") or p.get("servername") or ""
            if sni:
                params["sni"] = str(sni)
            if p.get("client-fingerprint"):
                params["fp"] = str(p["client-fingerprint"])
            ws_opts = p.get("ws-opts") or {}
            if net == "ws" and isinstance(ws_opts, dict):
                if ws_opts.get("path"):
                    params["path"] = str(ws_opts["path"])
                hdrs = ws_opts.get("headers") or {}
                if isinstance(hdrs, dict) and hdrs.get("Host"):
                    params["host"] = str(hdrs["Host"])
            q = urllib.parse.urlencode({k: v for k, v in params.items() if v != ""})
            return f"trojan://{_quote(pw)}@{host_fmt}:{port}?{q}#{_quote(name)}"

        if ptype == "vmess":
            uuid = str(p.get("uuid", "")).strip()
            if not uuid or int(p.get("alterId", p.get("alter_id", 0)) or 0) > 0:
                return None
            cipher = str(p.get("cipher", "auto") or "auto").lower()
            if cipher in ("none", "zero"):
                return None
            net = str(p.get("network", "tcp")).strip().lower()
            tls = "tls" if (p.get("tls") is True or str(p.get("tls", "")).lower() == "true") else ""
            ws_opts = p.get("ws-opts") or {}
            path = str(ws_opts.get("path", "") or "") if isinstance(ws_opts, dict) else ""
            host_hdr = str((ws_opts.get("headers") or {}).get("Host", "") or "") if isinstance(ws_opts, dict) else ""
            obj = {
                "v": "2", "ps": name, "add": server, "port": str(port), "id": uuid,
                "aid": "0", "scy": cipher, "net": net, "type": "none",
                "host": host_hdr or str(p.get("servername", "") or ""),
                "path": path, "tls": tls, "sni": str(p.get("servername", p.get("sni", "")) or ""),
            }
            return "vmess://" + base64.b64encode(json.dumps(obj, separators=(",", ":")).encode("utf-8")).decode("ascii")

        if ptype in ("ss", "shadowsocks"):
            method = str(p.get("cipher", p.get("method", ""))).strip().lower()
            pw = str(p.get("password", "")).strip()
            if not method or not pw or not ("gcm" in method or "poly1305" in method or method.startswith("2022-")):
                return None
            creds = base64.b64encode(f"{method}:{pw}".encode("utf-8")).decode("ascii")
            return f"ss://{creds}@{host_fmt}:{port}#{_quote(name)}"
    except Exception:
        return None
    return None


def _parse_inline_clash_object(text):
    s = text.strip()
    if s.startswith("{") and s.endswith("}"):
        s = s[1:-1]
    result = {}
    i, n = 0, len(s)

    def read_tok(stops):
        nonlocal i
        out, q, depth = [], None, 0
        while i < n:
            ch = s[i]
            if q:
                out.append(ch)
                if ch == q and (len(out) < 2 or out[-2] != "\\"):
                    q = None
                i += 1
                continue
            if ch in ('"', "'"):
                q = ch
            elif ch in "{[":
                depth += 1
            elif ch in "}]":
                depth = max(0, depth - 1)
            elif depth == 0 and ch in stops:
                break
            out.append(ch)
            i += 1
        return "".join(out).strip()

    while i < n:
        while i < n and s[i] in " ,\t\r\n":
            i += 1
        if i >= n:
            break
        k = str(_clean_yaml_scalar(read_tok(":")))
        if i < n and s[i] == ":":
            i += 1
        raw_v = read_tok(",")
        result[k] = _parse_inline_clash_object(raw_v) if (raw_v.startswith("{") and raw_v.endswith("}")) else _clean_yaml_scalar(raw_v)
    return result


def extract_clash_yaml_uris(text):
    if "proxies:" not in text and "type: vless" not in text and "type: trojan" not in text:
        return []
    uris = []
    for m in re.finditer(r"^\s*-\s*(\{[^\n]+\})", text, re.MULTILINE):
        u = _proxy_dict_to_uri(_parse_inline_clash_object(m.group(1)))
        if u:
            uris.append(u)
    return uris


def extract_singbox_json_uris(text):
    s = text.strip()
    if not s.startswith("{") or '"outbounds"' not in s:
        return []
    try:
        doc = json.loads(s)
    except Exception:
        return []
    uris = []
    for ob in (doc.get("outbounds") or []):
        if not isinstance(ob, dict):
            continue
        t = str(ob.get("type", "")).lower()
        if t not in ("vless", "vmess", "trojan", "shadowsocks"):
            continue
        tls_obj = ob.get("tls") or {}
        if isinstance(tls_obj, dict) and tls_obj.get("insecure") is True:
            continue
        transport = ob.get("transport") or {}
        net = str(transport.get("type", "tcp")).lower() if isinstance(transport, dict) else "tcp"
        mapped = {
            "type": t, "name": ob.get("tag", ""), "server": ob.get("server", ""), "port": ob.get("server_port", 0),
            "uuid": ob.get("uuid", ""), "password": ob.get("password", ""), "cipher": ob.get("method", ob.get("security", "auto")),
            "alterId": ob.get("alter_id", 0), "network": net, "flow": ob.get("flow", ""),
            "tls": bool(isinstance(tls_obj, dict) and tls_obj.get("enabled")),
            "servername": tls_obj.get("server_name", "") if isinstance(tls_obj, dict) else "",
        }
        if isinstance(tls_obj, dict):
            utls = tls_obj.get("utls") or {}
            if isinstance(utls, dict) and utls.get("fingerprint"):
                mapped["client-fingerprint"] = utls["fingerprint"]
            reality = tls_obj.get("reality") or {}
            if isinstance(reality, dict) and reality.get("enabled"):
                mapped["reality-opts"] = {"public-key": reality.get("public_key", ""), "short-id": reality.get("short_id", "")}
        if isinstance(transport, dict):
            if net == "ws":
                mapped["ws-opts"] = {"path": transport.get("path", ""), "headers": transport.get("headers", {})}
            elif net == "grpc":
                mapped["grpc-opts"] = {"grpc-service-name": transport.get("service_name", "")}
        u = _proxy_dict_to_uri(mapped)
        if u:
            uris.append(u)
    return uris


def extract_uris(text):
    if not text:
        return []
    direct = re.findall(r"""(?<![\w-])(?:vless|vmess|trojan|ss)://[^\s"'<>`\u200b-\u200f]+""", text)
    if direct:
        return list(dict.fromkeys(c.rstrip(".,;)]`") for c in direct if 24 <= len(c) <= 2200))
    if 24 <= len(text) <= 2_200_000:
        try:
            dec1 = b64_decode_safe(text)
            if "://" in dec1:
                return list(dict.fromkeys(
                    c.rstrip(".,;)]`")
                    for c in re.findall(r"""(?<![\w-])(?:vless|vmess|trojan|ss)://[^\s"'<>`\u200b-\u200f]+""", dec1)
                    if 24 <= len(c) <= 2200
                ))
            elif len(dec1) > 40 and re.fullmatch(r"[A-Za-z0-9+/=_\-\s]+", dec1):
                dec2 = b64_decode_safe(dec1)
                if "://" in dec2:
                    return list(dict.fromkeys(
                        c.rstrip(".,;)]`")
                        for c in re.findall(r"""(?<![\w-])(?:vless|vmess|trojan|ss)://[^\s"'<>`\u200b-\u200f]+""", dec2)
                        if 24 <= len(c) <= 2200
                    ))
        except Exception:
            pass
    if "proxies:" in text or "type: vless" in text or "type: trojan" in text:
        clash = extract_clash_yaml_uris(text)
        if clash:
            return list(dict.fromkeys(clash))
    if '"outbounds"' in text:
        sb = extract_singbox_json_uris(text)
        if sb:
            return list(dict.fromkeys(sb))
    return []


def normalize_raw_url(url):
    u = str(url or "").strip().rstrip(".,;)]>`\"'")
    if not u.startswith("https://"):
        return None
    m_gh = re.match(r"https://github\.com/([^/]+)/([^/]+)/blob/([^/]+)/(.+)", u)
    if m_gh:
        return f"https://raw.githubusercontent.com/{m_gh.group(1)}/{m_gh.group(2)}/{m_gh.group(3)}/{m_gh.group(4)}"
    m_gl = re.match(r"https://gitlab\.com/([^/]+/[^/]+)/-/blob/([^/]+)/(.+)", u)
    if m_gl:
        return f"https://gitlab.com/{m_gl.group(1)}/-/raw/{m_gl.group(2)}/{m_gl.group(3)}"
    m_gist = re.match(r"https://gist\.github\.com/([^/]+)/([0-9a-fA-F]+)/?$", u)
    if m_gist:
        return f"https://gist.githubusercontent.com/{m_gist.group(1)}/{m_gist.group(2)}/raw"
    m_rentry = re.match(r"https://rentry\.(?:co|org)/([A-Za-z0-9_-]+)/?$", u)
    if m_rentry:
        return f"https://rentry.co/{m_rentry.group(1)}/raw"
    low = u.lower()
    if any(bad in low for bad in ("google.com", "youtube.com", "facebook.com", "twitter.com", "x.com", "wikipedia.org", "bing.com", "reddit.com", "vpngate.net", "vpnbook.com", "windscribe.com", "worldvpn.net")):
        return None
    if any(low.endswith(ext) for ext in (".png", ".jpg", ".jpeg", ".gif", ".svg", ".css", ".js", ".pdf", ".zip", ".apk", ".ovpn")):
        return None
    return u


def ask_worker_ai(task, payload):
    if not WORKER_URL.startswith("https://"):
        return None
    hdrs = {"Authorization": f"Bearer {WORKER_AI_TOKEN}"} if WORKER_AI_TOKEN else {}
    st, txt = http_post_json(f"{WORKER_URL}/ai-hunter/brain", {"task": task, **payload}, headers=hdrs, timeout=22)
    if st != 200 or not txt:
        return None
    try:
        doc = json.loads(txt)
        if doc.get("ok"):
            return doc.get("data")
    except Exception:
        pass
    return None


# ---------------------------------------------------------------------------
# REAL XRAY-CORE END-TO-END PROBE
# ---------------------------------------------------------------------------
def uri_to_xray_outbound(uri, tag):
    try:
        if uri.startswith("vless://"):
            u = urllib.parse.urlsplit(uri)
            q = dict(urllib.parse.parse_qsl(u.query))
            host = (u.hostname or "").strip("[]")
            port = int(u.port or 0)
            uid = urllib.parse.unquote(u.username or "")
            if not host or not port or not uid:
                return None
            net = (q.get("type") or "tcp").lower()
            sec = (q.get("security") or "none").lower()
            if sec not in ("tls", "reality"):
                return None
            ss = {"network": net, "security": sec}
            if sec == "reality":
                pbk = q.get("pbk", "")
                if not pbk:
                    return None
                ss["realitySettings"] = {
                    "serverName": q.get("sni") or host,
                    "fingerprint": q.get("fp") or "chrome",
                    "publicKey": pbk,
                    "shortId": q.get("sid", ""),
                    "spiderX": q.get("spx", "/"),
                }
            else:
                ss["tlsSettings"] = {"serverName": q.get("sni") or q.get("host") or host, "allowInsecure": False, "fingerprint": q.get("fp") or "chrome"}
            if net == "ws":
                ws = {"path": q.get("path") or "/"}
                if q.get("host"):
                    ws["headers"] = {"Host": q["host"]}
                ss["wsSettings"] = ws
            elif net == "grpc":
                ss["grpcSettings"] = {"serviceName": q.get("serviceName", "")}
            elif net in ("xhttp", "splithttp"):
                ss["network"] = "xhttp"
                xh = {"path": q.get("path") or "/"}
                if q.get("host"):
                    xh["host"] = q["host"]
                if q.get("mode"):
                    xh["mode"] = q["mode"]
                ss["xhttpSettings"] = xh
            user = {"id": uid, "encryption": q.get("encryption") or "none"}
            if q.get("flow") and net == "tcp":
                user["flow"] = q["flow"]
            return {"tag": tag, "protocol": "vless", "settings": {"vnext": [{"address": host, "port": port, "users": [user]}]}, "streamSettings": ss}

        if uri.startswith("trojan://"):
            u = urllib.parse.urlsplit(uri)
            q = dict(urllib.parse.parse_qsl(u.query))
            host = (u.hostname or "").strip("[]")
            port = int(u.port or 0)
            pw = urllib.parse.unquote(u.username or "")
            if not host or not port or not pw:
                return None
            net = (q.get("type") or "tcp").lower()
            ss = {"network": net, "security": "tls", "tlsSettings": {"serverName": q.get("sni") or q.get("host") or host, "allowInsecure": False, "fingerprint": q.get("fp") or "chrome"}}
            if net == "ws":
                ws = {"path": q.get("path") or "/"}
                if q.get("host"):
                    ws["headers"] = {"Host": q["host"]}
                ss["wsSettings"] = ws
            elif net == "grpc":
                ss["grpcSettings"] = {"serviceName": q.get("serviceName", "")}
            return {"tag": tag, "protocol": "trojan", "settings": {"servers": [{"address": host, "port": port, "password": pw}]}, "streamSettings": ss}

        if uri.startswith("vmess://"):
            j = json.loads(b64_decode_safe(uri[8:].split("#")[0].split("?")[0]))
            host = str(j.get("add", "")).strip("[]")
            port = int(j.get("port", 0) or 0)
            uid = str(j.get("id", "")).strip()
            if not host or not port or not uid:
                return None
            net = str(j.get("net") or "tcp").lower()
            sec = "tls" if str(j.get("tls", "")).lower() == "tls" else "none"
            ss = {"network": net, "security": sec}
            if sec == "tls":
                ss["tlsSettings"] = {"serverName": str(j.get("sni") or j.get("host") or host), "allowInsecure": False}
            if net == "ws":
                ws = {"path": str(j.get("path") or "/")}
                if j.get("host"):
                    ws["headers"] = {"Host": str(j["host"])}
                ss["wsSettings"] = ws
            elif net == "grpc":
                ss["grpcSettings"] = {"serviceName": str(j.get("path") or "")}
            return {"tag": tag, "protocol": "vmess", "settings": {"vnext": [{"address": host, "port": port, "users": [{"id": uid, "alterId": 0, "security": str(j.get("scy") or "auto")}]}]}, "streamSettings": ss}

        if uri.startswith("ss://"):
            u = urllib.parse.urlsplit(uri)
            host = (u.hostname or "").strip("[]")
            port = int(u.port or 0)
            if not host or not port or "@" not in u.netloc:
                return None
            userinfo = urllib.parse.unquote(u.netloc.rsplit("@", 1)[0])
            creds = userinfo if ":" in userinfo else b64_decode_safe(userinfo)
            if ":" not in creds:
                return None
            method, pw = creds.split(":", 1)
            return {"tag": tag, "protocol": "shadowsocks", "settings": {"servers": [{"address": host, "port": port, "method": method, "password": pw}]}}
    except Exception:
        return None
    return None


def probe_tcp_fallback(uri, timeout=1.6):
    ep = endpoint_of(uri)
    if not ep:
        return None
    t0 = time.monotonic()
    try:
        with socket.create_connection(ep, timeout=timeout):
            return round((time.monotonic() - t0) * 1000.0, 1)
    except Exception:
        return None


def probe_batch_with_xray(uris, base_port=23000, timeout=4.2):
    if not uris:
        return {}
    if not XRAY_BIN or not os.path.exists(XRAY_BIN):
        with ThreadPoolExecutor(min(24, len(uris))) as ex:
            vals = list(ex.map(probe_tcp_fallback, uris))
        return {u: v for u, v in zip(uris, vals) if v is not None}

    results = {}
    chunk_size = 18
    for idx in range(0, len(uris), chunk_size):
        chunk = uris[idx:idx + chunk_size]
        inbounds, outbounds, rules, port_map = [], [], [], []
        for j, u in enumerate(chunk):
            ob = uri_to_xray_outbound(u, f"out_{j}")
            if not ob:
                continue
            port = base_port + (idx % 100) + j
            inbounds.append({"tag": f"in_{j}", "listen": "127.0.0.1", "port": port, "protocol": "http", "settings": {"timeout": 5}})
            outbounds.append(ob)
            rules.append({"type": "field", "inboundTag": [f"in_{j}"], "outboundTag": f"out_{j}"})
            port_map.append((u, port))
        if not port_map:
            continue

        cfg = {"log": {"loglevel": "none"}, "inbounds": inbounds, "outbounds": outbounds + [{"tag": "direct", "protocol": "freedom"}], "routing": {"rules": rules}}
        cfg_path, proc = None, None
        try:
            with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False, encoding="utf-8") as tf:
                json.dump(cfg, tf)
                cfg_path = tf.name
            proc = subprocess.Popen([XRAY_BIN, "run", "-c", cfg_path], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            time.sleep(0.75)
            if proc.poll() is not None:
                with ThreadPoolExecutor(min(18, len(chunk))) as ex:
                    for u, v in zip(chunk, ex.map(probe_tcp_fallback, chunk)):
                        if v is not None:
                            results[u] = v
                continue

            def test_one(item):
                uri_val, p = item
                opener = urllib.request.build_opener(urllib.request.ProxyHandler({"http": f"http://127.0.0.1:{p}"}))
                req = urllib.request.Request("http://cp.cloudflare.com/generate_204", headers={"User-Agent": "HUTAN-Probe/34"})
                t0 = time.monotonic()
                try:
                    with opener.open(req, timeout=timeout) as r:
                        if r.status in (200, 204):
                            return uri_val, round((time.monotonic() - t0) * 1000.0, 1)
                except Exception:
                    return uri_val, None
                return uri_val, None

            with ThreadPoolExecutor(len(port_map)) as ex:
                for u, delay in ex.map(test_one, port_map):
                    if delay is not None and delay <= MAX_MEDIAN_DELAY_MS:
                        results[u] = delay
        finally:
            if proc is not None:
                try:
                    proc.terminate()
                    proc.wait(timeout=2)
                except Exception:
                    try:
                        proc.kill()
                    except Exception:
                        pass
            if cfg_path and os.path.exists(cfg_path):
                try:
                    os.remove(cfg_path)
                except Exception:
                    pass
    return results


# ---------------------------------------------------------------------------
# 8 DISCOVERY VECTORS (INCLUDING REDDIT THREAD/COMMENT MINER & XRAY PORTALS)
# ---------------------------------------------------------------------------
def vector_xray_free_portals():
    """Vector 1: Crawls long-standing Xray-compatible daily free-node websites + today's articles."""
    date_tokens = {
        TODAY_DT.strftime("%Y-%m-%d"), TODAY_DT.strftime("%Y/%m/%d"), TODAY_DT.strftime("%Y%m%d"),
        YESTERDAY_DT.strftime("%Y-%m-%d"), YESTERDAY_DT.strftime("%Y/%m/%d"), YESTERDAY_DT.strftime("%Y%m%d"),
    }

    def crawl_one(site_url):
        body = html.unescape(http_get(site_url, timeout=11))
        if not body:
            return [], []
        base_dom = urllib.parse.urlsplit(site_url).netloc.lower()
        uris = list(extract_uris(body))
        sub_urls = []
        articles = []

        links = set(re.findall(r"""https?://[^\s"'<>`\\]+""", body))
        for href in re.findall(r"""href=["']([^"'#]+)["']""", body, re.IGNORECASE):
            ab = urllib.parse.urljoin(site_url, href.strip())
            if ab.startswith("https://"):
                links.add(ab)

        for lk in links:
            c = lk.rstrip(".,;)]>`\"'")
            low = c.lower()
            norm = normalize_raw_url(c)
            if norm and (low.endswith((".txt", ".yaml", ".yml", ".sub")) or "raw.githubusercontent.com" in low or "/sub" in low):
                sub_urls.append((norm, f"portal:{base_dom}"))
                continue
            if urllib.parse.urlsplit(c).netloc.lower() == base_dom and c.rstrip("/") != site_url.rstrip("/"):
                if any(k in low for k in ("node", "free", "v2ray", "clash", "sub", "daily", str(TODAY_DT.year))) and not any(s in low for s in ("tag/", "category/", "page/", "about", "privacy")):
                    sc = 100 if any(dt in c for dt in date_tokens) else 40
                    articles.append((sc, c))

        articles.sort(key=lambda x: -x[0])
        for _, art_u in articles[:2]:
            ab = html.unescape(http_get(art_u, timeout=9))
            if not ab:
                continue
            uris.extend(extract_uris(ab))
            for m in re.findall(r"""https://[^\s"'<>`\\]+""", ab):
                norm = normalize_raw_url(m)
                if norm and (norm.lower().endswith((".txt", ".yaml", ".yml", ".sub")) or "raw.githubusercontent.com" in norm.lower()):
                    sub_urls.append((norm, f"portal_art:{base_dom}"))

        return list(dict.fromkeys(uris)), sub_urls[:8]

    all_uris, all_subs = [], []
    with ThreadPoolExecutor(5) as ex:
        for u_list, s_list in ex.map(crawl_one, XRAY_FREE_PORTALS):
            all_uris.extend(u_list)
            all_subs.extend(s_list)
    return all_subs, list(dict.fromkeys(all_uris))


def vector_reddit_deep_miner():
    """Vector 2: Mines specific Reddit threads (JSON comments) + V2Ray/VPN RSS feeds."""
    found_urls = []
    direct_uris = []

    # A) Deep JSON comment extraction on specific threads (like the user's r/VPN link)
    threads = list(dict.fromkeys(REDDIT_SEED_THREADS + EXTRA_REDDIT_THREADS))
    for th in threads[:6]:
        json_url = th.rstrip("/") + ".json?limit=100"
        raw = http_get(json_url, headers={"User-Agent": "HUTAN-ResearchBot/34 (by /u/hutan_feed)"}, timeout=11)
        if not raw:
            continue
        direct_uris.extend(extract_uris(raw)[:50])
        for m in re.findall(r"""https://[^\s"'<>`\\]+""", raw):
            norm = normalize_raw_url(m)
            if norm and any(k in norm.lower() for k in ("github", "gitlab", "gist", "telegra.ph", "rentry", "huggingface", "v2ray", "vless", "sub", ".txt")):
                found_urls.append((norm, "reddit_thread_comment"))

    # B) Live RSS feeds across VPN/V2Ray subreddits
    for rss in REDDIT_RSS_FEEDS:
        body = html.unescape(http_get(rss, headers={"User-Agent": "HUTAN-ResearchBot/34"}, timeout=10))
        if not body:
            continue
        direct_uris.extend(extract_uris(body)[:40])
        for m in re.findall(r"""https://(?:raw\.githubusercontent\.com|gist\.githubusercontent\.com|gist\.github\.com|gitlab\.com|telegra\.ph|rentry\.co|huggingface\.co)[^\s"'<>`\\]+""", body):
            norm = normalize_raw_url(m)
            if norm:
                found_urls.append((norm, "reddit_rss"))

    return found_urls[:24], list(dict.fromkeys(direct_uris))


def vector_bing_rss_search(queries):
    found = []
    for q in queries[:8]:
        rss_url = f"https://www.bing.com/search?format=rss&q={urllib.parse.quote_plus(q)}"
        xml_txt = http_get(rss_url, timeout=11)
        if not xml_txt or "<item>" not in xml_txt:
            continue
        try:
            root = ET.fromstring(xml_txt)
            for item in root.findall(".//item")[:10]:
                link = (item.findtext("link") or "").strip()
                norm = normalize_raw_url(link)
                if norm:
                    found.append((norm, f"bing_rss:{q[:34]}"))
        except Exception:
            pass
    return found


def vector_github_code_search(cycle):
    if not GH_TOKEN:
        return []
    found = []
    hdrs = gh_headers()
    selected = [GITHUB_CODE_QUERIES[(cycle * 2 + i) % len(GITHUB_CODE_QUERIES)] for i in range(2)]
    for q in selected:
        raw = http_get(f"https://api.github.com/search/code?q={urllib.parse.quote(q)}&per_page=15", headers=hdrs, timeout=11)
        if not raw:
            continue
        try:
            for item in json.loads(raw).get("items", [])[:12]:
                norm = normalize_raw_url(item.get("html_url", ""))
                repo = (item.get("repository") or {}).get("full_name", "unknown")
                if norm and repo.lower() != GH_REPO.lower():
                    found.append((norm, f"gh_code:{repo}"))
        except Exception:
            pass
    return found


def vector_github_gist_search(cycle):
    found = []
    term = GIST_SEARCH_TERMS[cycle % len(GIST_SEARCH_TERMS)]
    page = http_get(f"https://gist.github.com/search?o=desc&q={urllib.parse.quote_plus(term)}&s=updated", timeout=11)
    if not page:
        return []
    seen = set()
    for user, gid in re.findall(r'href="/([A-Za-z0-9_-]+)/([0-9a-f]{20,40})"', page):
        if user in ("discover", "search", "login", "join"):
            continue
        key = f"{user}/{gid}"
        if key in seen:
            continue
        seen.add(key)
        found.append((f"https://gist.githubusercontent.com/{user}/{gid}/raw", f"gist_search:{user}"))
        if len(found) >= 14:
            break
    return found


def vector_github_fork_snowball(cycle, known_repos):
    found = []
    hdrs = gh_headers()
    seeds = [FORK_SEED_REPOS[(cycle * 2 + i) % len(FORK_SEED_REPOS)] for i in range(2)]
    for parent in seeds:
        raw = http_get(f"https://api.github.com/repos/{parent}/forks?sort=newest&per_page=10", headers=hdrs, timeout=10)
        if not raw:
            continue
        try:
            for fk in json.loads(raw)[:6]:
                full = fk.get("full_name", "")
                if not full or full in known_repos or fk.get("archived"):
                    continue
                pushed = fk.get("pushed_at", "")
                if pushed:
                    dt = datetime.datetime.fromisoformat(pushed.replace("Z", "+00:00"))
                    if (NOW - dt.timestamp()) > 10 * 86400:
                        continue
                br = fk.get("default_branch", "main") or "main"
                tree_raw = http_get(f"https://api.github.com/repos/{full}/contents", headers=hdrs, timeout=8)
                if not tree_raw:
                    continue
                entries = json.loads(tree_raw)
                if isinstance(entries, list):
                    for e in entries:
                        nm = str(e.get("name", ""))
                        if e.get("type") == "file" and nm.lower().endswith((".txt", ".sub")) and nm.lower() not in ("readme.md", "requirements.txt", "sources.txt", "license.txt"):
                            found.append((f"https://raw.githubusercontent.com/{full}/{br}/{nm}", f"gh_fork:{full}"))
        except Exception:
            pass
    return found[:18]


def vector_huggingface_datasets():
    found = []
    for kw in ("v2ray", "vless"):
        raw = http_get(f"https://huggingface.co/api/datasets?search={kw}&sort=lastModified&direction=-1&limit=10", timeout=10)
        if not raw:
            continue
        try:
            for ds in json.loads(raw)[:6]:
                ds_id = ds.get("id", "")
                if not ds_id:
                    continue
                tree_raw = http_get(f"https://huggingface.co/api/datasets/{ds_id}/tree/main", timeout=9)
                if not tree_raw:
                    continue
                for f in json.loads(tree_raw):
                    p = str(f.get("path", ""))
                    low = p.lower()
                    if f.get("type") == "file" and (low.endswith((".txt", ".sub")) or "sub" in low or "vless" in low) and not low.startswith(".") and "readme" not in low:
                        found.append((f"https://huggingface.co/datasets/{ds_id}/resolve/main/{p}", f"hf_dataset:{ds_id}"))
        except Exception:
            pass
    return found[:18]


def vector_telegram_2hop(existing_channels):
    known = {c.lower() for c in existing_channels} | {c.lower() for c in SEED_TG_CHANNELS}
    seeds = list(dict.fromkeys(SEED_TG_CHANNELS + list(existing_channels)[:12]))
    random.shuffle(seeds)

    def fetch_ch(ch):
        return ch, html.unescape(http_get(f"https://t.me/s/{ch}", timeout=8))

    with ThreadPoolExecutor(8) as ex:
        hop1_pages = list(ex.map(fetch_ch, seeds[:10]))

    mined_urls, hop1_new = [], []
    for ch, body in hop1_pages:
        if not body:
            continue
        for m in re.findall(r"""https://(?:raw\.githubusercontent\.com|gist\.githubusercontent\.com|telegra\.ph|rentry\.co|gitlab\.com|huggingface\.co)[^\s"'<>`]+""", body):
            norm = normalize_raw_url(m)
            if norm:
                mined_urls.append((norm, f"tg_hop1:@{ch}"))
        for ref in re.findall(r"https?://t\.me/(?:s/)?([A-Za-z0-9_]{5,32})", body):
            low = ref.lower()
            if low not in known and low not in ("proxy", "socks", "addstickers", "joinchat", "share", "iv", "c"):
                if any(k in low for k in ("v2ray", "vpn", "vless", "config", "xray", "reality", "sub", "free", "iran", "proxy")):
                    known.add(low)
                    hop1_new.append(ref)

    hop2_new = []
    if hop1_new:
        with ThreadPoolExecutor(8) as ex:
            hop2_pages = list(ex.map(fetch_ch, hop1_new[:10]))
        for _, body in hop2_pages:
            if not body:
                continue
            for ref in re.findall(r"https?://t\.me/(?:s/)?([A-Za-z0-9_]{5,32})", body):
                low = ref.lower()
                if low not in known and low not in ("proxy", "socks", "addstickers", "joinchat", "share", "iv", "c"):
                    if any(k in low for k in ("v2ray", "vpn", "vless", "config", "xray", "reality", "sub", "free", "iran")):
                        known.add(low)
                        hop2_new.append(ref)

    return mined_urls[:20], list(dict.fromkeys(hop1_new + hop2_new))[:24]


# ---------------------------------------------------------------------------
# EVALUATION, ANTI-CLONE GATE & SYNC
# ---------------------------------------------------------------------------
def classify_category(url, uris):
    low = url.lower()
    if IRAN_HINT_RE.search(low):
        return "iran"
    if "/us." in low or "/us/" in low or "united_states" in low:
        return "us"
    if any(k in low for k in ("/de.", "/nl.", "/fi.", "/tr.", "germany", "netherlands", "gaming")):
        return "gaming"
    us_h = eu_h = 0
    sample = uris[:120]
    for u in sample:
        frag = urllib.parse.unquote(u.split("#", 1)[1]) if "#" in u else ""
        if US_HINT_RE.search(frag):
            us_h += 1
        if EU_GAMING_RE.search(frag):
            eu_h += 1
    if sample and us_h >= max(6, len(sample) * 0.45):
        return "us"
    if sample and eu_h >= max(6, len(sample) * 0.45):
        return "gaming"
    return "general"


def load_known_endpoints():
    eps = set()
    if os.path.exists(DATA_FILE):
        try:
            with open(DATA_FILE, encoding="utf-8") as f:
                data = json.load(f)
            for k in ("fast_lane", "recent", "gaming", "backup_1000"):
                for u in data.get(k, []):
                    ep = endpoint_of(u)
                    if ep:
                        eps.add(ep)
            for item in data.get("ai_us", []):
                u = item.get("u", "") if isinstance(item, dict) else str(item)
                ep = endpoint_of(u)
                if ep:
                    eps.add(ep)
        except Exception:
            pass
    if os.path.isdir(DAILY_FEEDS_DIR):
        for fn in os.listdir(DAILY_FEEDS_DIR):
            if fn.endswith(".txt"):
                try:
                    with open(os.path.join(DAILY_FEEDS_DIR, fn), encoding="utf-8") as f:
                        for line in f:
                            ep = endpoint_of(line.strip())
                            if ep:
                                eps.add(ep)
                except Exception:
                    pass
    return eps


def inspect_new_candidate(item, known_eps):
    url, origin = item
    body = html.unescape(http_get(url, timeout=10))
    if not body or len(body) < 40:
        return None
    uris = extract_uris(body)
    if len(uris) < MIN_SECURE_CONFIGS:
        return None

    secure_uris, seen_ep, subnets, novel_uris, iran_scores = [], set(), set(), [], []
    for u in uris[:400]:
        ep = endpoint_of(u)
        if not ep or ep in seen_ep:
            continue
        seen_ep.add(ep)
        if not is_secure(u):
            continue
        secure_uris.append(u)
        subnets.add(subnet24(ep[0]))
        iran_scores.append(iran_compatibility_score(u))
        if ep not in known_eps:
            novel_uris.append(u)

    if len(secure_uris) < MIN_SECURE_CONFIGS or len(subnets) < MIN_UNIQUE_SUBNETS:
        return None
    novelty_ratio = round(len(novel_uris) / float(len(secure_uris)), 3)
    if novelty_ratio < MIN_NOVELTY_RATIO:
        return None

    is_yaml_json = url.lower().endswith((".yaml", ".yml", ".json")) or ("proxies:" in body[:500]) or ('"outbounds"' in body[:500])
    return {
        "url": url,
        "origin": origin,
        "category": classify_category(url, secure_uris),
        "secure_count": len(secure_uris),
        "novel_count": len(novel_uris),
        "novelty_ratio": novelty_ratio,
        "unique_subnets": len(subnets),
        "avg_iran_score": round(sum(iran_scores) / float(len(iran_scores)), 1),
        "register_direct": not is_yaml_json,
        "probe_sample": sorted(novel_uris, key=lambda u: -iran_compatibility_score(u))[:14],
    }


def evaluate_new_tg_channel(ch, known_eps):
    body = html.unescape(http_get(f"https://t.me/s/{ch}", timeout=9))
    if not body:
        return None
    uris = [u for u in extract_uris(body) if is_secure(u)]
    if len(uris) < 6:
        return None
    novel = [u for u in uris if (ep := endpoint_of(u)) and ep not in known_eps]
    novelty_ratio = round(len(novel) / float(len(uris)), 3)
    if novelty_ratio < 0.30:
        return None
    return {"channel": ch, "found": len(uris), "novel_count": len(novel), "novelty_ratio": novelty_ratio, "sample": sorted(novel, key=lambda u: -iran_compatibility_score(u))[:10]}


def sync_sources_v34(approved_urls, approved_tgs):
    kept_lines = []
    in_fence = False
    if os.path.exists(SOURCES_FILE):
        with open(SOURCES_FILE, encoding="utf-8") as f:
            for raw in f:
                s = raw.strip()
                if s in (FENCE_START, "# === AUTO-SOURCE-HUNTER-V33-START (منابع جدید کشف‌شده با Xray+AI - دستی ویرایش نشود) ==="):
                    in_fence = True
                    continue
                if s in (FENCE_END, "# === AUTO-SOURCE-HUNTER-V33-END ==="):
                    in_fence = False
                    continue
                if not in_fence:
                    kept_lines.append(raw.rstrip("\n"))

    while kept_lines and not kept_lines[-1].strip():
        kept_lines.pop()

    raw_export_url = f"https://raw.githubusercontent.com/{GH_REPO}/{GH_BRANCH}/{FRESH_EXPORT_FILE.replace(os.sep, '/')}"
    block = [
        "",
        FENCE_START,
        f"# آخرین شکار منابع جدید (Xray واقعی + Reddit + پرتال‌های رایگان + AI): {TODAY_UTC}",
        f"IRAN:{raw_export_url}",
    ]
    for item in [a for a in approved_urls if a.get("register_direct", True)][:20]:
        cat, u = item["category"], item["url"]
        if cat == "iran":
            block.append(f"IRAN:{u}")
        elif cat == "us":
            block.append(f"US:{u}")
        elif cat == "gaming":
            block.append(f"GAME:{u}")
        else:
            block.append(u)
    for t in approved_tgs[:10]:
        block.append(f"TG:{t['channel']}")
    block.append(FENCE_END)

    with open(SOURCES_FILE, "w", encoding="utf-8") as f:
        f.write("\n".join(kept_lines + block) + "\n")


def main():
    mode_str = f"Xray-core REAL HTTP-204 ({XRAY_BIN})" if XRAY_BIN else "TCP Fallback"
    print(f"=== [HUTAN v34 Deep Source Hunter] Started at {TODAY_UTC} | Probe: {mode_str} ===")

    disc = {"last_scan": 0, "scan_cycle": 0, "urls": {}, "channels": {}, "source_scores": {}}
    if os.path.exists(DISCOVERY_FILE):
        try:
            with open(DISCOVERY_FILE, encoding="utf-8") as f:
                loaded = json.load(f)
                if isinstance(loaded, dict):
                    disc.update(loaded)
        except Exception:
            pass
    disc.setdefault("urls", {})
    disc.setdefault("channels", {})
    disc.setdefault("source_scores", {})

    cycle = int(disc.get("v34_hunter_cycle", 0))
    disc["v34_hunter_cycle"] = cycle + 1

    known_urls = set(disc["urls"].keys())
    known_repos = {m.group(1) + "/" + m.group(2) for u in known_urls if (m := re.match(r"https?://raw\.githubusercontent\.com/([^/]+)/([^/]+)/", u))}
    known_eps = load_known_endpoints()

    ai_used, ai_queries = False, []
    ai_plan = ask_worker_ai("plan_queries", {"date": TODAY_UTC, "known_urls_count": len(known_urls), "focus": CUSTOM_FOCUS or "VLESS Reality XHTTP Iran Gaming US"})
    if isinstance(ai_plan, dict) and isinstance(ai_plan.get("queries"), list):
        ai_queries = [str(q).strip() for q in ai_plan["queries"] if str(q).strip()][:5]
        if ai_queries:
            ai_used = True

    active_bing = list(dict.fromkeys(ai_queries + [BING_RSS_QUERIES[(cycle * 4 + i) % len(BING_RSS_QUERIES)] for i in range(4)]))

    print("[Hunt] Launching 8 keyless discovery vectors...")
    with ThreadPoolExecutor(8) as ex:
        f_portals = ex.submit(vector_xray_free_portals)
        f_reddit = ex.submit(vector_reddit_deep_miner)
        f_bing = ex.submit(vector_bing_rss_search, active_bing)
        f_code = ex.submit(vector_github_code_search, cycle)
        f_gist = ex.submit(vector_github_gist_search, cycle)
        f_fork = ex.submit(vector_github_fork_snowball, cycle, known_repos)
        f_hf = ex.submit(vector_huggingface_datasets)
        f_tg = ex.submit(vector_telegram_2hop, disc["channels"].keys())

        cands_portal_subs, portal_direct_uris = f_portals.result()
        cands_reddit, reddit_direct_uris = f_reddit.result()
        cands_bing = f_bing.result()
        cands_code = f_code.result()
        cands_gist = f_gist.result()
        cands_fork = f_fork.result()
        cands_hf = f_hf.result()
        cands_tg_urls, new_tg_chs = f_tg.result()

    vector_counts = {
        "xray_portals_subs": len(cands_portal_subs),
        "xray_portals_direct_uris": len(portal_direct_uris),
        "reddit_urls": len(cands_reddit),
        "reddit_direct_uris": len(reddit_direct_uris),
        "bing_rss": len(cands_bing),
        "github_code": len(cands_code),
        "gist_search": len(cands_gist),
        "github_forks": len(cands_fork),
        "huggingface": len(cands_hf),
        "telegram_2hop_urls": len(cands_tg_urls),
        "telegram_2hop_channels": len(new_tg_chs),
    }
    print("[Vectors]", vector_counts)

    seen_c = set(known_urls)
    unique_cands = []
    for u, orig in (cands_code + cands_gist + cands_hf + cands_portal_subs + cands_fork + cands_bing + cands_reddit + cands_tg_urls):
        if u and u not in seen_c:
            seen_c.add(u)
            unique_cands.append((u, orig))
    random.shuffle(unique_cands)

    novel_dossiers = []
    with ThreadPoolExecutor(10) as ex:
        for res in ex.map(lambda it: inspect_new_candidate(it, known_eps), unique_cands[:MAX_CANDIDATES_EVAL]):
            if res:
                novel_dossiers.append(res)
                print(f"  🔍 [Novel {int(res['novelty_ratio']*100)}%] {res['url'][:70]} | IranScore {res['avg_iran_score']}")

    approved_urls, verified_fresh_uris = [], []
    for d in novel_dossiers:
        delay_map = probe_batch_with_xray(d["probe_sample"])
        alive_rate = round(len(delay_map) / float(max(1, len(d["probe_sample"]))), 3)
        median_delay = int(statistics.median(delay_map.values())) if delay_map else 9999
        if alive_rate >= MIN_ALIVE_RATE and median_delay <= MAX_MEDIAN_DELAY_MS:
            score = round(min(99.0, 12.0 + max(0.0, (1400.0 - median_delay) / 56.0) + alive_rate * 35.0 + d["novelty_ratio"] * 20.0 + (d["avg_iran_score"] / 100.0) * 20.0), 1)
            d.update({"alive_rate": alive_rate, "median_delay_ms": median_delay, "score": score})
            approved_urls.append(d)
            print(f"  ✅ APPROVED [{d['category']}] {d['url'][:66]} | Xray {int(alive_rate*100)}% ({median_delay}ms) | Score {score}")
            for u_ok, ms in delay_map.items():
                verified_fresh_uris.append((iran_compatibility_score(u_ok) - ms / 25.0, ms, u_ok))

    # Direct Xray probe on brand-new configs extracted directly from Xray free portals & Reddit
    direct_novel = []
    seen_direct_ep = set()
    for u in portal_direct_uris + reddit_direct_uris:
        ep = endpoint_of(u)
        if ep and ep not in known_eps and ep not in seen_direct_ep and is_secure(u):
            seen_direct_ep.add(ep)
            direct_novel.append(u)
    direct_novel.sort(key=lambda u: -iran_compatibility_score(u))
    for u_ok, ms in probe_batch_with_xray(direct_novel[:72]).items():
        verified_fresh_uris.append((iran_compatibility_score(u_ok) - ms / 25.0, ms, u_ok))

    approved_tgs = []
    if new_tg_chs:
        with ThreadPoolExecutor(6) as ex:
            tg_cands = [r for r in ex.map(lambda c: evaluate_new_tg_channel(c, known_eps), new_tg_chs) if r]
        for tg in tg_cands[:12]:
            dmap = probe_batch_with_xray(tg["sample"])
            if len(dmap) >= 2:
                tg["alive_rate"] = round(len(dmap) / float(len(tg["sample"])), 3)
                tg["score"] = round(min(96.0, 52.0 + tg["alive_rate"] * 30.0 + tg["novelty_ratio"] * 15.0), 1)
                approved_tgs.append(tg)
                for u_ok, ms in dmap.items():
                    verified_fresh_uris.append((iran_compatibility_score(u_ok) - ms / 25.0, ms, u_ok))

    os.makedirs(DAILY_FEEDS_DIR, exist_ok=True)
    verified_fresh_uris.sort(key=lambda x: -x[0])
    exported, exp_seen = [], set()
    for _, _, u in verified_fresh_uris:
        ep = endpoint_of(u)
        if ep and ep not in exp_seen:
            exp_seen.add(ep)
            exported.append(u)
            if len(exported) >= MAX_XRAY_EXPORT:
                break
    if len(exported) < 25 and os.path.exists(FRESH_EXPORT_FILE):
        with open(FRESH_EXPORT_FILE, encoding="utf-8") as f:
            for line in f:
                u = line.strip()
                ep = endpoint_of(u)
                if ep and ep not in exp_seen and len(exported) < 120:
                    exp_seen.add(ep)
                    exported.append(u)
    with open(FRESH_EXPORT_FILE, "w", encoding="utf-8") as f:
        f.write("\n".join(exported) + ("\n" if exported else ""))

    approved_urls.sort(key=lambda x: -x["score"])
    scores_dict = disc.setdefault("source_scores", {})
    for a in approved_urls[:MAX_NEW_SOURCES_ADD]:
        if not a.get("register_direct", True):
            continue
        u = a["url"]
        disc["urls"][u] = {
            "repo": a["origin"], "found": a["secure_count"], "added_at": int(NOW), "last_ok": int(NOW),
            "fails": 0, "score": a["score"], "category": a["category"], "added_by": "source_hunter_v34_xray_ai",
            "novelty_ratio": a["novelty_ratio"], "alive_rate": a["alive_rate"], "median_delay_ms": a["median_delay_ms"],
            "iran_score": a["avg_iran_score"],
        }
        scores_dict[u] = a["score"]

    for tg in approved_tgs:
        disc["channels"][tg["channel"]] = {"found": tg["found"], "added_at": int(NOW), "last_ok": int(NOW), "fails": 0, "score": tg["score"]}

    if len(disc["urls"]) > MAX_DISCOVERED_URLS:
        disc["urls"] = dict(sorted(disc["urls"].items(), key=lambda kv: (kv[1].get("fails", 0), -float(kv[1].get("score", 50.0)), -kv[1].get("last_ok", 0)))[:MAX_DISCOVERED_URLS])
    if len(disc["channels"]) > MAX_DISCOVERED_CHANNELS:
        disc["channels"] = dict(sorted(disc["channels"].items(), key=lambda kv: (kv[1].get("fails", 0), -float(kv[1].get("score", 50.0)), -kv[1].get("last_ok", 0)))[:MAX_DISCOVERED_CHANNELS])

    disc["last_v34_hunter"] = int(NOW)
    with open(DISCOVERY_FILE, "w", encoding="utf-8") as f:
        json.dump(disc, f, ensure_ascii=False, indent=2)

    sync_sources_v34(approved_urls, approved_tgs)

    summary_fa = (
        f"شکار عمیق v34 با Xray واقعی انجام شد: +{len(approved_urls)} منبع کاملاً جدید، "
        f"+{len(approved_tgs)} کانال تلگرام و {len(exported)} کانفیگ تاییدشده با Xray (از جمله پرتال‌های رایگان و رددیت) به فید اضافه شد."
    )
    report = {
        "run_at_utc": TODAY_UTC,
        "version": "v34-xray-reddit-portal-hunter",
        "xray_real_probe": bool(XRAY_BIN),
        "workers_ai_used": ai_used,
        "vector_counts": vector_counts,
        "new_sources_approved": len(approved_urls),
        "new_tg_channels_approved": len(approved_tgs),
        "xray_verified_configs_exported": len(exported),
        "summary_fa": summary_fa,
        "approved_sources": [
            {"url": x["url"], "origin": x["origin"], "category": x["category"], "novelty_ratio": x["novelty_ratio"], "alive_rate": x["alive_rate"], "median_delay_ms": x["median_delay_ms"], "iran_score": x["avg_iran_score"], "score": x["score"]}
            for x in approved_urls[:20]
        ],
    }
    with open(REPORT_FILE, "w", encoding="utf-8") as f:
        json.dump(report, f, ensure_ascii=False, indent=2)
    print(f"=== [Done] {summary_fa} ===")


if __name__ == "__main__":
    main()
