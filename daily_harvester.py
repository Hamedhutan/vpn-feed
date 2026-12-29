#!/usr/bin/env python3
"""
HUTAN v32 — Super Multi-Engine Daily Fresh-Source & Website Harvester (`daily_harvester.py`)

Runs automatically every 4 hours (6x daily via GitHub Actions) with ZERO extra API keys.
Feeds fresh, TCP-verified, secure configs from BOTH long-standing free VPN websites AND
continuously discovered GitHub/GitLab/Codeberg/Gist/Telegram sources directly into HUTAN VPN.

6 Integrated Engines:
  1. Long-Standing Public Free VPN Websites & Daily Blog Crawler:
       - Direct HTML + 1-hop daily article follower (V2Nodes, NodeFree, ClashNode,
         FreeV2rayNode, V2Cross, WindowsClashNode, V2RayTuijian, etc.)
       - Evergreen high-trust public mirrors (Barabama/FreeNodes, free-nodes/v2rayfree,
         OpenRay, MahsaFreeConfig, Barry-Far, MatinGhanbari, TVC, SoroushMirzaei,
         V2RayAggregator, NoMoreWalls, ConfigForge-V2Ray, MrMohebi, etc.)
  2. Universal Multi-Format Parser & Converter (Pure Python stdlib — zero pip deps):
       - Raw URIs (`vless://`, `vmess://`, `trojan://`, `ss://`)
       - Base64 / Double-Base64 subscriptions
       - Clash / Mihomo YAML (`proxies:` — both inline `{...}` & multi-line blocks) -> standard URIs
       - Sing-box JSON (`outbounds:`) -> standard URIs
  3. Meta-Aggregator & Directory Miner:
       - Harvests active subscription URLs from public master directories
         (`cmliu/SubsCheck-URLs`, `mermeroo/V2RAY-and-CLASH-Subscription-Links`, etc.)
  4. Multi-Platform Fresh Repo Hunter (48h-72h pushed):
       - GitHub Repositories (16 rotating Iran / Reality / XHTTP / Gaming / US AI queries, 3-level tree scan)
       - GitHub Public Gists, GitLab Public Projects, Codeberg Active Repos
  5. Telegram Public Channel Graph Crawler:
       - Extracts 48h-fresh configs, mines shared raw/website URLs, discovers active VPN channels
  6. Verified Daily Bank Publisher (`daily_feeds/*.txt`) + Self-Healing Registry:
       - TCP-probes & RTT-ranks extracted web/Clash/Sing-box configs
       - Exports categorized, /24-subnet-diversified pools:
           `daily_feeds/iran.txt`, `daily_feeds/gaming.txt`, `daily_feeds/us.txt`, `daily_feeds/general.txt`
       - Auto-registers them + top verified external feeds in `sources.txt` & `discovered_sources.json`
         so `update.py` automatically packs & ECDSA-signs them into `data.json` every 10 minutes!
"""

import base64
import datetime
import html
import json
import os
import random
import re
import socket
import statistics
import time
import urllib.error
import urllib.parse
import urllib.request
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor

NOW = time.time()
TODAY_DT = datetime.datetime.fromtimestamp(NOW, tz=datetime.timezone.utc)
TODAY_UTC = TODAY_DT.strftime("%Y-%m-%d %H:%M UTC")
YESTERDAY_DT = TODAY_DT - datetime.timedelta(days=1)

GH_TOKEN = os.environ.get("GITHUB_TOKEN", "").strip()
GH_REPO = os.environ.get("GITHUB_REPOSITORY", "hamedhutan/vpn-feed").strip()
GH_BRANCH = os.environ.get("GITHUB_REF_NAME", "main").strip() or "main"
EXTRA_QUERY = os.environ.get("HARVEST_QUERY", "").strip()
WORKER_URL = os.environ.get("WORKER_URL", "").strip().rstrip("/")

DISCOVERY_FILE = "discovered_sources.json"
SOURCES_FILE = "sources.txt"
DATA_FILE = "data.json"
REPORT_FILE = "daily_harvester_report.json"
DAILY_FEEDS_DIR = "daily_feeds"

AUTO_START_MARK = "# === AUTO-DAILY-HARVESTER-START (مدیریت خودکار روزانه - دستی ویرایش نشود) ==="
AUTO_END_MARK = "# === AUTO-DAILY-HARVESTER-END ==="

# Strict quality & performance limits (tuned to finish cleanly within ~5-8 min in GitHub Actions)
MIN_SECURE_CONFIGS = 10
MIN_ALIVE_RATE = 0.22
MIN_UNIQUE_SUBNETS = 3
MAX_MEDIAN_RTT_MS = 650
PROBE_SAMPLE_SIZE = 24
MAX_URL_CANDIDATES = 85
MAX_TG_CANDIDATES = 30
MAX_DISCOVERED_URLS = 260
MAX_DISCOVERED_CHANNELS = 60

# Direct verified daily export caps (merged into data.json by update.py)
EXPORT_CAPS = {
    "iran": 650,
    "gaming": 450,
    "us": 450,
    "general": 1400,
}

# ---------------------------------------------------------------------------
# 1. LONG-STANDING PUBLIC FREE VPN WEBSITES & EVERGREEN PUBLIC AGGREGATORS
#    (Sites & crawlers that have continuously provided free daily nodes for years)
# ---------------------------------------------------------------------------
PUBLIC_FREE_WEBSITES = [
    # Classic daily free-node websites & portals (HTML + daily article links + Clash/V2Ray subs)
    ("general", "https://www.v2nodes.com/"),
    ("general", "https://nodefree.net/f/freenode"),
    ("general", "https://clashnode.cc/"),
    ("general", "https://www.freev2raynode.com/free-node-subscription/"),
    ("general", "https://v2cross.com/1884.html"),
    ("general", "https://windowsclashnode.github.io/"),
    ("general", "https://v2raytuijian.github.io/"),
    ("general", "https://freeclashnode.com/"),
    ("general", "https://clashgithub.com/"),
    ("general", "https://v2rayshare.net/"),
    ("general", "https://mibei77.com/"),
    ("general", "https://freenode.me/"),
]

# Long-standing, high-trust public aggregator feeds (updated every 15min - 24h for years)
EVERGREEN_FEEDS = [
    # Multi-site web crawlers (scrape nodev2ray, freeclashnode, v2rayshare, clashmeta, etc. daily)
    ("general", "https://raw.githubusercontent.com/Barabama/FreeNodes/main/nodes/merged.txt"),
    ("general", "https://raw.githubusercontent.com/Barabama/FreeNodes/main/nodes/merged.yaml"),
    ("general", "https://raw.githubusercontent.com/free-nodes/v2rayfree/main/sub"),
    ("general", "https://raw.githubusercontent.com/free-nodes/clashfree/main/clash.yml"),
    ("general", "https://raw.githubusercontent.com/peasoft/NoMoreWalls/master/list_raw.txt"),
    ("general", "https://raw.githubusercontent.com/mahdibland/V2RayAggregator/master/sub/sub_merge.txt"),
    ("general", "https://raw.githubusercontent.com/mahdibland/V2RayAggregator/master/Eternity"),
    ("general", "https://raw.githubusercontent.com/barry-far/V2ray-Config/main/All_Configs_Sub.txt"),
    ("general", "https://raw.githubusercontent.com/barry-far/V2ray-Config/main/Splitted-By-Protocol/vless.txt"),
    ("general", "https://raw.githubusercontent.com/barry-far/V2ray-Config/main/Splitted-By-Protocol/trojan.txt"),
    ("general", "https://raw.githubusercontent.com/MatinGhanbari/v2ray-configs/main/subscriptions/v2ray/super-sub.txt"),
    ("general", "https://raw.githubusercontent.com/MatinGhanbari/v2ray-configs/main/subscriptions/filtered/subs/vless.txt"),
    ("general", "https://raw.githubusercontent.com/MatinGhanbari/v2ray-configs/main/subscriptions/filtered/subs/trojan.txt"),
    ("general", "https://raw.githubusercontent.com/Epodonios/v2ray-configs/main/All_Configs_Sub.txt"),
    ("general", "https://raw.githubusercontent.com/Epodonios/v2ray-configs/main/Splitted-By-Protocol/vless.txt"),
    ("general", "https://raw.githubusercontent.com/SoliSpirit/v2ray-configs/main/Protocols/vless.txt"),
    ("general", "https://raw.githubusercontent.com/SoliSpirit/v2ray-configs/main/Protocols/trojan.txt"),
    ("general", "https://raw.githubusercontent.com/yebekhe/TVC/main/subscriptions/xray/normal/reality"),
    ("general", "https://raw.githubusercontent.com/yebekhe/TVC/main/subscriptions/xray/normal/mix"),
    ("general", "https://raw.githubusercontent.com/soroushmirzaei/telegram-configs-collector/main/protocols/reality"),
    ("general", "https://raw.githubusercontent.com/soroushmirzaei/telegram-configs-collector/main/protocols/vless"),
    ("general", "https://raw.githubusercontent.com/soroushmirzaei/telegram-configs-collector/main/protocols/trojan"),
    ("general", "https://raw.githubusercontent.com/MrMohebi/xray-proxy-grabber-telegram/master/collected-proxies/row-url/actives.txt"),
    ("general", "https://raw.githubusercontent.com/ShatakVPN/ConfigForge-V2Ray/main/configs/all.txt"),
    ("general", "https://raw.githubusercontent.com/ALIILAPRO/v2rayNG-Config/main/sub.txt"),
    ("general", "https://raw.githubusercontent.com/roosterkid/openproxylist/main/V2RAY_RAW.txt"),
    ("general", "https://raw.githubusercontent.com/Leon406/SubCrawler/main/sub/share/vless"),
    ("general", "https://raw.githubusercontent.com/Leon406/SubCrawler/main/sub/share/tr"),
    ("general", "https://raw.githubusercontent.com/aiboboxx/v2rayfree/main/v2"),
    ("general", "https://raw.githubusercontent.com/mfuu/v2ray/master/v2ray"),
    ("general", "https://raw.githubusercontent.com/ermaozi/get_subscribe/main/subscribe/v2ray.txt"),
    ("general", "https://raw.githubusercontent.com/Pawdroid/Free-servers/main/sub"),
    # Iran-optimized evergreen sources (MCI / Irancell / Rightel / Reality)
    ("iran", "https://raw.githubusercontent.com/sakha1370/OpenRay/refs/heads/main/output_iran/iran_top100_checked.txt"),
    ("iran", "https://raw.githubusercontent.com/sakha1370/OpenRay/refs/heads/main/output_iran/mci_top100.txt"),
    ("iran", "https://raw.githubusercontent.com/sakha1370/OpenRay/refs/heads/main/output_iran/irancell_top100.txt"),
    ("iran", "https://raw.githubusercontent.com/sakha1370/OpenRay/refs/heads/main/output/all_valid_proxies.txt"),
    ("iran", "https://raw.githubusercontent.com/0xRadikal/Free-v2ray-Configs/main/iran/configs.txt"),
    ("iran", "https://raw.githubusercontent.com/0xRadikal/Free-v2ray-Configs/main/secure/configs.txt"),
    ("iran", "https://raw.githubusercontent.com/mahsanet/MahsaFreeConfig/refs/heads/main/mci/sub_1.txt"),
    ("iran", "https://raw.githubusercontent.com/mahsanet/MahsaFreeConfig/refs/heads/main/mtn/sub_1.txt"),
    ("iran", "https://raw.githubusercontent.com/Bllare/V2ray-Configs/main/MCI"),
    ("iran", "https://raw.githubusercontent.com/Bllare/V2ray-Configs/main/Irancell"),
    ("iran", "https://raw.githubusercontent.com/morpheusadam/v2ray-config/main/subs/bundles/iran.txt"),
    # Low-ping Gaming EU / ME evergreen sources
    ("gaming", "https://raw.githubusercontent.com/Epodonios/v2ray-configs/main/Splitted-By-Country/DE.txt"),
    ("gaming", "https://raw.githubusercontent.com/Epodonios/v2ray-configs/main/Splitted-By-Country/NL.txt"),
    ("gaming", "https://raw.githubusercontent.com/Epodonios/v2ray-configs/main/Splitted-By-Country/FI.txt"),
    ("gaming", "https://raw.githubusercontent.com/Epodonios/v2ray-configs/main/Splitted-By-Country/TR.txt"),
    ("gaming", "https://raw.githubusercontent.com/SoliSpirit/v2ray-configs/main/Countries/Germany.txt"),
    ("gaming", "https://raw.githubusercontent.com/SoliSpirit/v2ray-configs/main/Countries/Netherlands.txt"),
    ("gaming", "https://raw.githubusercontent.com/SoliSpirit/v2ray-configs/main/Countries/Finland.txt"),
    ("gaming", "https://raw.githubusercontent.com/0xRadikal/Free-v2ray-Configs/main/fast/configs.txt"),
    ("gaming", "https://raw.githubusercontent.com/yebekhe/TVC/main/subscriptions/location/normal/DE"),
    ("gaming", "https://raw.githubusercontent.com/yebekhe/TVC/main/subscriptions/location/normal/NL"),
    # Dedicated US AI evergreen sources
    ("us", "https://raw.githubusercontent.com/Epodonios/v2ray-configs/main/Splitted-By-Country/US.txt"),
    ("us", "https://raw.githubusercontent.com/SoliSpirit/v2ray-configs/main/Countries/United_States.txt"),
    ("us", "https://raw.githubusercontent.com/sakha1370/OpenRay/refs/heads/main/output_country/US.txt"),
    ("us", "https://raw.githubusercontent.com/yebekhe/TVC/main/subscriptions/location/normal/US"),
    ("us", "https://raw.githubusercontent.com/barry-far/V2ray-Config/main/Splitted-By-Country/US.txt"),
    ("us", "https://raw.githubusercontent.com/mahdibland/V2RayAggregator/master/sub/splitted/us.txt"),
    ("us", "https://raw.githubusercontent.com/0xRadikal/Free-v2ray-Configs/main/countries/US.txt"),
]

# Master public directories of free subscription URLs (Engine 3: Meta-Aggregator Mining)
META_DIRECTORY_URLS = [
    "https://raw.githubusercontent.com/cmliu/cmliu/main/SubsCheck-URLs",
    "https://raw.githubusercontent.com/mermeroo/V2RAY-and-CLASH-Subscription-Links/main/SUB%20LINKS",
    "https://raw.githubusercontent.com/morpheusadam/v2ray-config/main/subs/all.txt",
]

# Rotating search queries across GitHub (Engine 4)
QUERY_BANK = [
    ("iran", "vless reality iran"),
    ("iran", "v2ray configs mci OR irancell OR iran"),
    ("iran", "xray xhttp OR splithttp configs"),
    ("iran", "free v2ray iran reality sub"),
    ("gaming", "v2ray configs DE.txt OR Germany OR Netherlands"),
    ("gaming", "vless reality gaming OR low ping europe"),
    ("gaming", "trojan vless frankfurt OR amsterdam sub"),
    ("us", "v2ray configs US.txt OR United_States"),
    ("us", "vless trojan usa subscription"),
    ("general", "free v2ray configs sub.txt"),
    ("general", "v2rayng All_Configs_Sub.txt"),
    ("general", "xray vless trojan subscription"),
    ("general", "telegram configs collector v2ray"),
    ("general", "clash free nodes daily yaml"),
    ("general", "sing-box free nodes vless"),
    ("general", "shadowsocks 2022 vless vmess raw sub"),
]

SEED_TG_CHANNELS = [
    "irmartin", "VlessConfig", "Reality_V2ray", "v2ray_free_conf", "v2ray_configs_pool",
    "ConfigsHUB", "v2rayng_org", "PrivateVPNs", "V2RayRoot", "v2ray_sub",
    "V2rayCollector", "free_v2rayyy", "v2rayNG_Matsuri", "v2ray_saz",
    "azadNETproxy", "DirectVPN", "V2rayNGn", "v2ray_outlineir",
]

SUB_DIR_HINTS = (
    "sub", "subs", "subscription", "subscriptions", "output", "output_iran",
    "output_country", "configs", "config", "splitted", "protocols", "protocol",
    "countries", "country", "iran", "v2ray", "xray", "share", "normal", "export",
    "nodes", "filtered", "collected-proxies",
)

COMMON_RAW_FILES = (
    "All_Configs_Sub.txt", "all_configs_sub.txt", "sub.txt", "sub_merge.txt",
    "vless.txt", "reality.txt", "trojan.txt", "configs.txt", "mix.txt", "mix",
    "iran.txt", "US.txt", "DE.txt", "NL.txt", "Sub1.txt", "nodes/merged.txt",
)

IGNORE_FILENAMES = {
    "readme.md", "license", "license.txt", "license.md", "requirements.txt",
    "sources.txt", "package.json", "package-lock.json", "pyproject.toml",
    "dockerfile", "makefile", ".gitignore", "robots.txt", "humans.txt",
    "daily_harvester_report.json", "ai_scout_report.json", "freshness_state.json",
    "discovered_sources.json", "data.json",
}

US_HINT_RE = re.compile(
    r"(?:🇺🇸|\b(?:US|USA|UNITED[\s_-]*STATES|ASHBURN|VIRGINIA|CALIFORNIA|LOS[\s_-]*ANGELES|"
    r"SAN[\s_-]*JOSE|DALLAS|TEXAS|NEW[\s_-]*YORK|MIAMI|CHICAGO|SEATTLE|ATLANTA|NEWARK|SILICON)\b)",
    re.IGNORECASE,
)
EU_GAMING_RE = re.compile(
    r"(?:🇩🇪|🇳🇱|🇫🇮|🇹🇷|🇦🇪|🇫🇷|🇵🇱|🇦🇹|🇬🇧|🇸🇪|\b(?:DE|NL|FI|TR|AE|FR|PL|AT|UK|GB|SE|"
    r"GERMANY|FRANKFURT|AMSTERDAM|HELSINKI|TURKEY|ISTANBUL|FINLAND|NETHERLANDS|FRANCE)\b)",
    re.IGNORECASE,
)
IRAN_HINT_RE = re.compile(
    r"(?:iran|mci|irancell|mtn|rightel|mokhaberat|hamrah|shatel|tci)",
    re.IGNORECASE,
)


# ---------------------------------------------------------------------------
# HTTP & SECURITY HELPERS
# ---------------------------------------------------------------------------
def http_get(url, headers=None, timeout=11, max_bytes=2_500_000):
    try:
        hdrs = {
            "User-Agent": (
                "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
            ),
            "Accept": "text/html,application/xhtml+xml,text/plain,application/json,*/*;q=0.8",
            "Accept-Language": "en-US,en;q=0.9",
            "Cache-Control": "no-cache",
            "Pragma": "no-cache",
        }
        if headers:
            hdrs.update(headers)
        req = urllib.request.Request(url, headers=hdrs)
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return resp.read(max_bytes).decode("utf-8", errors="ignore")
    except Exception:
        return ""


def gh_headers():
    h = {"Accept": "application/vnd.github+json", "User-Agent": "HUTAN-DailyHarvester/32"}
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
    if not h or h in ("localhost", "0.0.0.0") or h.endswith((".local", ".lan", ".internal")):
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


def classify_bucket(uri):
    low = uri.lower()
    if low.startswith("vless://"):
        if "security=reality" in low:
            return "vless_reality"
        if "type=xhttp" in low or "type=splithttp" in low:
            return "vless_xhttp"
        if "type=grpc" in low:
            return "vless_grpc"
        if "type=ws" in low or "type=httpupgrade" in low:
            return "vless_ws"
        return "vless_other"
    if low.startswith("trojan://"):
        return "trojan"
    if low.startswith("vmess://"):
        return "vmess"
    if low.startswith("ss://"):
        return "ss"
    return "other"


def subnet24(host):
    if re.match(r"^\d{1,3}(\.\d{1,3}){3}$", host):
        p = host.split(".")
        return f"{p[0]}.{p[1]}.{p[2]}"
    p = host.split(".")
    return ".".join(p[-2:]) if len(p) >= 2 else host


def tcp_probe_rtt(uri, timeout=1.3):
    ep = endpoint_of(uri)
    if not ep:
        return None
    t0 = time.monotonic()
    try:
        with socket.create_connection(ep, timeout=timeout):
            return (time.monotonic() - t0) * 1000.0
    except Exception:
        return None


# ---------------------------------------------------------------------------
# 2. UNIVERSAL MULTI-FORMAT PARSER (RAW + BASE64 + CLASH YAML + SING-BOX JSON)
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
    """Converts a Clash/Mihomo or Sing-box proxy dict into a standard V2Ray/Xray URI."""
    try:
        ptype = str(p.get("type", "")).strip().lower()
        server = str(p.get("server", "")).strip()
        port = int(p.get("port", 0) or 0)
        name = str(p.get("name", p.get("tag", ""))).strip() or f"{server}:{port}"
        if not server or not (1 <= port <= 65535) or is_private_or_bogon(server):
            return None

        # Reject insecure certs explicitly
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
                return None  # Reject plaintext VLESS

            sni = p.get("servername") or p.get("sni") or ""
            if sni:
                params["sni"] = str(sni)
            fp = p.get("client-fingerprint") or p.get("fingerprint") or ""
            if fp:
                params["fp"] = str(fp)
            flow = p.get("flow") or ""
            if flow:
                params["flow"] = str(flow)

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
            fp = p.get("client-fingerprint") or ""
            if fp:
                params["fp"] = str(fp)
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
            return f"trojan://{_quote(pw)}@{host_fmt}:{port}?{q}#{_quote(name)}"

        if ptype == "vmess":
            uuid = str(p.get("uuid", "")).strip()
            if not uuid:
                return None
            aid = int(p.get("alterId", p.get("alter_id", 0)) or 0)
            if aid > 0:
                return None
            cipher = str(p.get("cipher", "auto") or "auto").lower()
            if cipher in ("none", "zero"):
                return None
            net = str(p.get("network", "tcp")).strip().lower()
            tls = "tls" if (p.get("tls") is True or str(p.get("tls", "")).lower() == "true") else ""
            ws_opts = p.get("ws-opts") or {}
            path = ""
            host_hdr = ""
            if isinstance(ws_opts, dict):
                path = str(ws_opts.get("path", "") or "")
                hdrs = ws_opts.get("headers") or {}
                if isinstance(hdrs, dict):
                    host_hdr = str(hdrs.get("Host", "") or "")
            obj = {
                "v": "2",
                "ps": name,
                "add": server,
                "port": str(port),
                "id": uuid,
                "aid": "0",
                "scy": cipher,
                "net": net,
                "type": "none",
                "host": host_hdr or str(p.get("servername", "") or ""),
                "path": path,
                "tls": tls,
                "sni": str(p.get("servername", p.get("sni", "")) or ""),
            }
            encoded = base64.b64encode(json.dumps(obj, separators=(",", ":")).encode("utf-8")).decode("ascii")
            return f"vmess://{encoded}"

        if ptype in ("ss", "shadowsocks"):
            method = str(p.get("cipher", p.get("method", ""))).strip().lower()
            pw = str(p.get("password", "")).strip()
            if not method or not pw:
                return None
            if not ("gcm" in method or "poly1305" in method or method.startswith("2022-")):
                return None
            creds = base64.b64encode(f"{method}:{pw}".encode("utf-8")).decode("ascii")
            return f"ss://{creds}@{host_fmt}:{port}#{_quote(name)}"
    except Exception:
        return None
    return None


def _parse_inline_clash_object(text):
    """Parses Clash inline flow-style YAML dict: {name: X, type: vless, server: ..., ws-opts: {path: /}}."""
    s = text.strip()
    if s.startswith("{") and s.endswith("}"):
        s = s[1:-1]
    result = {}
    i = 0
    n = len(s)

    def read_token(stop_chars):
        nonlocal i
        out = []
        quote = None
        depth = 0
        while i < n:
            ch = s[i]
            if quote:
                out.append(ch)
                if ch == quote and (len(out) < 2 or out[-2] != "\\"):
                    quote = None
                i += 1
                continue
            if ch in ('"', "'"):
                quote = ch
                out.append(ch)
                i += 1
                continue
            if ch in "{[":
                depth += 1
                out.append(ch)
                i += 1
                continue
            if ch in "}]":
                depth = max(0, depth - 1)
                out.append(ch)
                i += 1
                continue
            if depth == 0 and ch in stop_chars:
                break
            out.append(ch)
            i += 1
        return "".join(out).strip()

    while i < n:
        while i < n and s[i] in " ,\t\r\n":
            i += 1
        if i >= n:
            break
        key = _clean_yaml_scalar(read_token(":"))
        if i < n and s[i] == ":":
            i += 1
        raw_val = read_token(",")
        if isinstance(raw_val, str) and raw_val.startswith("{") and raw_val.endswith("}"):
            result[str(key)] = _parse_inline_clash_object(raw_val)
        else:
            result[str(key)] = _clean_yaml_scalar(raw_val)
    return result


def extract_clash_yaml_uris(text):
    """Extracts proxies from Clash / Mihomo YAML (both inline `- {...}` and multi-line YAML)."""
    if "proxies:" not in text and "type: vless" not in text and "type: trojan" not in text and "type: vmess" not in text:
        return []
    uris = []

    # A) Inline flow-style items:  - {name: ..., type: vless, server: ..., port: 443, ...}
    for m in re.finditer(r"^\s*-\s*(\{[^\n]+\})", text, re.MULTILINE):
        obj = _parse_inline_clash_object(m.group(1))
        u = _proxy_dict_to_uri(obj)
        if u:
            uris.append(u)

    # B) Multi-line YAML proxy blocks under `proxies:`
    lines = text.splitlines()
    in_proxies = False
    cur = None
    cur_subkey = None
    cur_subsubkey = None

    def flush_cur():
        nonlocal cur
        if cur:
            u = _proxy_dict_to_uri(cur)
            if u:
                uris.append(u)
            cur = None

    for line in lines:
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            continue
        indent = len(line) - len(line.lstrip(" "))
        if indent == 0:
            if stripped.startswith("proxies:"):
                in_proxies = True
                continue
            elif in_proxies and re.match(r"^[A-Za-z0-9_-]+\s*:", stripped):
                flush_cur()
                in_proxies = False
                continue
        if not in_proxies:
            continue

        if stripped.startswith("- "):
            rest = stripped[2:].strip()
            if rest.startswith("{"):
                continue  # already handled in pass A
            flush_cur()
            cur = {}
            cur_subkey = None
            cur_subsubkey = None
            if ":" in rest:
                k, v = rest.split(":", 1)
                cur[k.strip()] = _clean_yaml_scalar(v)
        elif cur is not None and ":" in stripped:
            k, v = stripped.split(":", 1)
            k = k.strip()
            v_str = v.strip()
            if indent <= 4:
                cur_subkey = None
                cur_subsubkey = None
                if not v_str:
                    cur[k] = {}
                    cur_subkey = k
                elif v_str.startswith("{") and v_str.endswith("}"):
                    cur[k] = _parse_inline_clash_object(v_str)
                else:
                    cur[k] = _clean_yaml_scalar(v_str)
            elif cur_subkey and isinstance(cur.get(cur_subkey), dict):
                if indent <= 6:
                    cur_subsubkey = None
                    if not v_str:
                        cur[cur_subkey][k] = {}
                        cur_subsubkey = k
                    else:
                        cur[cur_subkey][k] = _clean_yaml_scalar(v_str)
                elif cur_subsubkey and isinstance(cur[cur_subkey].get(cur_subsubkey), dict):
                    cur[cur_subkey][cur_subsubkey][k] = _clean_yaml_scalar(v_str)

    flush_cur()
    return uris


def extract_singbox_json_uris(text):
    """Extracts proxies from Sing-box JSON configs (`outbounds`)."""
    s = text.strip()
    if not s.startswith("{") or '"outbounds"' not in s:
        return []
    try:
        doc = json.loads(s)
    except Exception:
        return []
    outbounds = doc.get("outbounds")
    if not isinstance(outbounds, list):
        return []

    uris = []
    for ob in outbounds:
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
            "type": t,
            "name": ob.get("tag", ""),
            "server": ob.get("server", ""),
            "port": ob.get("server_port", 0),
            "uuid": ob.get("uuid", ""),
            "password": ob.get("password", ""),
            "cipher": ob.get("method", ob.get("security", "auto")),
            "alterId": ob.get("alter_id", 0),
            "network": net,
            "flow": ob.get("flow", ""),
            "tls": bool(isinstance(tls_obj, dict) and tls_obj.get("enabled")),
            "servername": tls_obj.get("server_name", "") if isinstance(tls_obj, dict) else "",
        }
        if isinstance(tls_obj, dict):
            utls = tls_obj.get("utls") or {}
            if isinstance(utls, dict) and utls.get("fingerprint"):
                mapped["client-fingerprint"] = utls["fingerprint"]
            reality = tls_obj.get("reality") or {}
            if isinstance(reality, dict) and reality.get("enabled"):
                mapped["reality-opts"] = {
                    "public-key": reality.get("public_key", ""),
                    "short-id": reality.get("short_id", ""),
                }
        if isinstance(transport, dict):
            if net == "ws":
                mapped["ws-opts"] = {"path": transport.get("path", ""), "headers": transport.get("headers", {})}
            elif net == "grpc":
                mapped["grpc-opts"] = {"grpc-service-name": transport.get("service_name", "")}
        u = _proxy_dict_to_uri(mapped)
        if u:
            uris.append(u)
    return uris


def extract_all_uris(text):
    """Master extractor: raw URIs + Base64/Double-Base64 + Clash YAML + Sing-box JSON."""
    if not text:
        return []
    found = []

    # 1) Direct URIs in plain text / HTML
    direct = re.findall(r"""(?<![\w-])(?:vless|vmess|trojan|ss)://[^\s"'<>`\u200b-\u200f]+""", text)
    if direct:
        found.extend(c.rstrip(".,;)]`") for c in direct if 24 <= len(c) <= 2200)

    # 2) Base64 / Double-Base64 decoded body
    if not direct and 24 <= len(text) <= 2_500_000:
        try:
            dec1 = b64_decode_safe(text)
            if "://" in dec1:
                found.extend(
                    c.rstrip(".,;)]`")
                    for c in re.findall(r"""(?<![\w-])(?:vless|vmess|trojan|ss)://[^\s"'<>`\u200b-\u200f]+""", dec1)
                    if 24 <= len(c) <= 2200
                )
            elif len(dec1) > 40 and re.fullmatch(r"[A-Za-z0-9+/=_\-\s]+", dec1):
                dec2 = b64_decode_safe(dec1)
                if "://" in dec2:
                    found.extend(
                        c.rstrip(".,;)]`")
                        for c in re.findall(r"""(?<![\w-])(?:vless|vmess|trojan|ss)://[^\s"'<>`\u200b-\u200f]+""", dec2)
                        if 24 <= len(c) <= 2200
                    )
        except Exception:
            pass

    # 3) Clash / Mihomo YAML
    if not found and ("proxies:" in text or "type: vless" in text or "type: trojan" in text):
        found.extend(extract_clash_yaml_uris(text))

    # 4) Sing-box JSON
    if not found and '"outbounds"' in text:
        found.extend(extract_singbox_json_uris(text))

    return list(dict.fromkeys(found))


# ---------------------------------------------------------------------------
# 3. URL NORMALIZATION & WEBSITE / DAILY-BLOG SCRAPER (ENGINE 1)
# ---------------------------------------------------------------------------
def github_repo_of(url):
    m = re.match(r"https?://raw\.githubusercontent\.com/([^/]+)/([^/]+)/", url)
    return f"{m.group(1)}/{m.group(2)}" if m else None


def normalize_raw_url(url):
    u = str(url or "").strip().rstrip(".,;)]>`\"'")
    if not u.startswith("https://"):
        return None
    m = re.match(r"https://github\.com/([^/]+)/([^/]+)/blob/([^/]+)/(.+)", u)
    if m:
        return f"https://raw.githubusercontent.com/{m.group(1)}/{m.group(2)}/{m.group(3)}/{m.group(4)}"
    low = u.lower()
    if (
        "raw.githubusercontent.com/" in low
        or "cdn.jsdelivr.net/gh/" in low
        or ("gitlab.com/" in low and "/-/raw/" in low)
        or ("codeberg.org/" in low and "/raw/" in low)
        or "gist.githubusercontent.com/" in low
    ):
        return u
    return None


def _is_subscription_like_url(u):
    low = u.lower()
    if any(low.endswith(ext) for ext in (".png", ".jpg", ".jpeg", ".gif", ".svg", ".css", ".js", ".ico", ".woff", ".woff2", ".pdf", ".zip")):
        return False
    if any(bad in low for bad in ("google.com", "youtube.com", "twitter.com", "facebook.com", "cloudflare.com", "w3.org", "schema.org")):
        return False
    if any(low.endswith(ext) for ext in (".txt", ".yaml", ".yml", ".sub", ".json", "/sub", "/v2ray", "/clash")):
        return True
    if any(kw in low for kw in ("raw.githubusercontent.com", "cdn.jsdelivr.net/gh", "/uploads/", "/sub/", "subscribe", "v2ray", "vless", "clash", "freenode")):
        return True
    return False


def scrape_public_website(site_item):
    """
    Scrapes a long-standing free VPN website:
      - Extracts inline configs directly from the page
      - Extracts direct subscription URLs (.txt / .yaml / raw github / uploads)
      - Follows up to 3 freshest daily article links (prioritizing today/yesterday dates)
        and harvests configs + subscription URLs from them!
    """
    hint_cat, site_url = site_item
    body = html.unescape(http_get(site_url, timeout=12))
    if not body:
        return {"site": site_url, "uris": [], "sub_urls": []}

    parsed_base = urllib.parse.urlsplit(site_url)
    base_domain = parsed_base.netloc.lower()

    collected_uris = list(extract_all_uris(body))
    sub_urls = set()
    article_links = []

    # Date patterns to prioritize today's & yesterday's daily posts
    date_tokens = {
        TODAY_DT.strftime("%Y-%m-%d"),
        TODAY_DT.strftime("%Y/%m/%d"),
        TODAY_DT.strftime("%Y%m%d"),
        f"{TODAY_DT.year}-{TODAY_DT.month}-{TODAY_DT.day}",
        YESTERDAY_DT.strftime("%Y-%m-%d"),
        YESTERDAY_DT.strftime("%Y/%m/%d"),
        YESTERDAY_DT.strftime("%Y%m%d"),
    }

    # Extract all absolute + relative hrefs and plain URLs
    raw_links = set(re.findall(r"""https?://[^\s"'<>`\\]+""", body))
    for href in re.findall(r"""href=["']([^"'#]+)["']""", body, re.IGNORECASE):
        abs_u = urllib.parse.urljoin(site_url, href.strip())
        if abs_u.startswith("https://"):
            raw_links.add(abs_u)

    for link in raw_links:
        clean = link.rstrip(".,;)]>`\"'")
        low = clean.lower()
        norm = normalize_raw_url(clean)
        if norm and _is_subscription_like_url(norm):
            sub_urls.add(norm)
            continue
        if any(low.endswith(ext) for ext in (".txt", ".yaml", ".yml", ".sub")) and _is_subscription_like_url(clean):
            sub_urls.add(clean)
            continue
        # Candidate daily blog post on the same domain
        lp = urllib.parse.urlsplit(clean)
        if lp.netloc.lower() == base_domain and clean.rstrip("/") != site_url.rstrip("/"):
            if any(low.endswith(ext) for ext in (".html", ".htm", "/")) or any(
                kw in low for kw in ("node", "free", "v2ray", "clash", "sub", "daily", "update", "2025", "2026", "archives", "p/")
            ):
                if not any(skip in low for skip in ("tag/", "category/", "page/", "about", "privacy", "contact", "login", "wp-json", "feed")):
                    score = 100 if any(dt in clean for dt in date_tokens) else (50 if ("2026" in clean or "daily" in low or "node" in low) else 10)
                    article_links.append((score, clean))

    # Follow top 3 freshest daily articles on this website (1 hop deep)
    article_links.sort(key=lambda x: -x[0])
    seen_art = set()
    followed = 0
    for _, art_url in article_links:
        if art_url in seen_art or followed >= 3:
            continue
        seen_art.add(art_url)
        followed += 1
        art_body = html.unescape(http_get(art_url, timeout=10))
        if not art_body:
            continue
        collected_uris.extend(extract_all_uris(art_body))
        for m in re.findall(r"""https://[^\s"'<>`\\]+""", art_body):
            c = m.rstrip(".,;)]>`\"'")
            norm = normalize_raw_url(c)
            if norm and _is_subscription_like_url(norm):
                sub_urls.add(norm)
            elif any(c.lower().endswith(ext) for ext in (".txt", ".yaml", ".yml", ".sub")) and _is_subscription_like_url(c):
                sub_urls.add(c)

    # Fetch up to 6 discovered subscription files directly from this site (including .yaml & .txt!)
    for sub_u in list(sub_urls)[:6]:
        sub_body = http_get(sub_u, timeout=10)
        if sub_body:
            collected_uris.extend(extract_all_uris(sub_body))

    return {
        "site": site_url,
        "hint_cat": hint_cat,
        "uris": list(dict.fromkeys(collected_uris)),
        "sub_urls": list(sub_urls)[:12],
    }


def fetch_evergreen_feed(item):
    hint_cat, url = item
    body = http_get(url, timeout=11)
    if not body:
        return hint_cat, url, []
    return hint_cat, url, extract_all_uris(body)


def mine_meta_directories():
    """Engine 3: Pulls external subscription links from master public directories."""
    mined = []
    for m_url in META_DIRECTORY_URLS:
        body = http_get(m_url, timeout=10)
        if not body:
            continue
        for line in body.splitlines():
            line = line.strip()
            if not line or line.startswith("#"):
                continue
            for m in re.findall(r"""https://[^\s"'<>`]+""", line):
                norm = normalize_raw_url(m) or (m.rstrip(".,;)]") if _is_subscription_like_url(m) else None)
                if norm:
                    mined.append((norm, "general", f"meta_dir:{github_repo_of(m_url) or 'web'}"))
    random.shuffle(mined)
    return mined[:45]


# ---------------------------------------------------------------------------
# 4. MULTI-PLATFORM FRESH REPO & TELEGRAM HUNTERS (ENGINES 4 & 5)
# ---------------------------------------------------------------------------
def inspect_github_repo(full_name, branch="main"):
    hdrs = gh_headers()
    found = []

    def list_dir(subpath=""):
        api = f"https://api.github.com/repos/{full_name}/contents/{subpath}".rstrip("/")
        raw = http_get(api, headers=hdrs, timeout=8)
        if not raw:
            return [], []
        try:
            entries = json.loads(raw)
            if not isinstance(entries, list):
                return [], []
            files, dirs = [], []
            for e in entries:
                name = str(e.get("name", ""))
                low = name.lower()
                path = str(e.get("path", name))
                if e.get("type") == "file":
                    if low in IGNORE_FILENAMES or low.endswith((".py", ".js", ".sh", ".png", ".jpg", ".apk", ".zip", ".md")):
                        continue
                    if low.endswith((".txt", ".sub", ".yaml", ".yml")) or any(
                        k in low for k in ("sub", "vless", "reality", "trojan", "vmess", "mix", "config", "iran", "mci", "mtn")
                    ):
                        files.append(path)
                elif e.get("type") == "dir" and any(h in low for h in SUB_DIR_HINTS):
                    dirs.append(path)
            return files, dirs
        except Exception:
            return [], []

    root_files, sub_dirs = list_dir("")
    found.extend(root_files[:4])
    for sd in sub_dirs[:3]:
        sf, sub_sub = list_dir(sd)
        found.extend(sf[:3])
        for ssd in sub_sub[:1]:
            ssf, _ = list_dir(ssd)
            found.extend(ssf[:2])
    if not found:
        found = list(COMMON_RAW_FILES[:4])
    return [f"https://raw.githubusercontent.com/{full_name}/{branch}/{p}" for p in dict.fromkeys(found)][:7]


def hunt_github_repos(cycle, known_repos):
    since_72h = datetime.datetime.fromtimestamp(NOW - 3 * 86400, tz=datetime.timezone.utc).strftime("%Y-%m-%d")
    hdrs = gh_headers()

    selected = [QUERY_BANK[(cycle * 4 + i) % len(QUERY_BANK)] for i in range(4)]
    if EXTRA_QUERY:
        selected.insert(0, ("general", EXTRA_QUERY))

    candidates = []
    seen_repos = set(known_repos)

    for cat, query in selected:
        q = urllib.parse.quote(f"{query} pushed:>={since_72h}")
        api = f"https://api.github.com/search/repositories?q={q}&sort=updated&order=desc&per_page=10"
        raw = http_get(api, headers=hdrs, timeout=10)
        if not raw:
            continue
        try:
            for repo in json.loads(raw).get("items", [])[:7]:
                full = repo.get("full_name", "")
                if not full or repo.get("archived") or full in seen_repos:
                    continue
                seen_repos.add(full)
                branch = repo.get("default_branch", "main") or "main"
                for raw_u in inspect_github_repo(full, branch):
                    candidates.append((raw_u, cat, f"github:{full}"))
        except Exception:
            pass
    return candidates


def hunt_gitlab_codeberg_gists():
    candidates = []
    gl_raw = http_get(
        "https://gitlab.com/api/v4/projects?search=v2ray&order_by=last_activity_at&sort=desc&per_page=10",
        timeout=10,
    )
    if gl_raw:
        try:
            items = json.loads(gl_raw)
            if isinstance(items, list):
                for p in items[:7]:
                    pp = p.get("path_with_namespace", "")
                    br = p.get("default_branch", "main") or "main"
                    if not pp:
                        continue
                    for fn in ("sub.txt", "All_Configs_Sub.txt", "vless.txt", "configs.txt", "mix.txt"):
                        candidates.append((f"https://gitlab.com/{pp}/-/raw/{br}/{fn}", "general", f"gitlab:{pp}"))
        except Exception:
            pass

    cb_raw = http_get("https://codeberg.org/api/v1/repos/search?q=v2ray&sort=updated&limit=8", timeout=9)
    if cb_raw:
        try:
            for r in json.loads(cb_raw).get("data", [])[:6]:
                full = r.get("full_name", "")
                br = r.get("default_branch", "main") or "main"
                if not full:
                    continue
                for fn in ("sub.txt", "vless.txt", "configs.txt"):
                    candidates.append((f"https://codeberg.org/{full}/raw/branch/{br}/{fn}", "general", f"codeberg:{full}"))
        except Exception:
            pass

    gist_raw = http_get("https://api.github.com/gists/public?per_page=40", headers=gh_headers(), timeout=9)
    if gist_raw:
        try:
            for g in json.loads(gist_raw):
                desc = (g.get("description") or "").lower()
                for fn, fm in (g.get("files") or {}).items():
                    if any(k in f"{desc} {fn.lower()}" for k in ("vless", "v2ray", "xray", "trojan", "vmess", "reality", "clash")):
                        ru = fm.get("raw_url", "")
                        if ru:
                            candidates.append((ru, "general", f"gist:{fn[:36]}"))
        except Exception:
            pass

    return candidates


def hunt_telegram_graph(existing_channels):
    seeds = list(dict.fromkeys(SEED_TG_CHANNELS + list(existing_channels)[:18]))
    random.shuffle(seeds)
    seeds = seeds[:16]

    def fetch_tg(ch):
        return ch, html.unescape(http_get(f"https://t.me/s/{ch}", timeout=8))

    with ThreadPoolExecutor(10) as ex:
        pages = list(ex.map(fetch_tg, seeds))

    mined_urls = []
    direct_tg_uris = []
    seen_ch = {c.lower() for c in existing_channels} | {c.lower() for c in SEED_TG_CHANNELS}
    new_ch_candidates = []

    for ch, body in pages:
        if not body:
            continue
        direct_tg_uris.extend(extract_all_uris(body)[:80])
        for m in re.findall(r"""https://[^\s"'<>`]+""", body):
            norm = normalize_raw_url(m)
            if norm and _is_subscription_like_url(norm):
                mined_urls.append((norm, "general", f"tg_mined:@{ch}"))
        for ref in re.findall(r"https?://t\.me/(?:s/)?([A-Za-z0-9_]{5,32})", body):
            low = ref.lower()
            if low in seen_ch or low in ("proxy", "socks", "addstickers", "joinchat", "share", "iv", "c"):
                continue
            if any(k in low for k in ("v2ray", "vpn", "vless", "config", "xray", "reality", "sub", "proxy", "free", "iran")):
                seen_ch.add(low)
                new_ch_candidates.append(ref)

    return mined_urls, new_ch_candidates[:MAX_TG_CANDIDATES], list(dict.fromkeys(direct_tg_uris))


# ---------------------------------------------------------------------------
# 5. VERIFICATION, CATEGORIZATION, DAILY BANK EXPORT & SELF-HEALING
# ---------------------------------------------------------------------------
def classify_category(url, hint_cat, secure_uris):
    low = url.lower()
    if IRAN_HINT_RE.search(low) or hint_cat == "iran":
        return "iran"
    if "/us." in low or "/us/" in low or "united_states" in low or hint_cat == "us":
        return "us"
    if any(k in low for k in ("/de.", "/nl.", "/fi.", "/tr.", "germany", "netherlands", "finland", "turkey", "gaming")) or hint_cat == "gaming":
        return "gaming"

    us_hits = 0
    eu_hits = 0
    sample = secure_uris[:150]
    for u in sample:
        frag = urllib.parse.unquote(u.split("#", 1)[1]) if "#" in u else ""
        if US_HINT_RE.search(frag):
            us_hits += 1
        if EU_GAMING_RE.search(frag):
            eu_hits += 1
    if sample and us_hits >= max(8, len(sample) * 0.45):
        return "us"
    if sample and eu_hits >= max(8, len(sample) * 0.45):
        return "gaming"
    return "general"


def evaluate_url_candidate(item, existing_eps):
    url, hint_cat, origin = item
    body = http_get(url, timeout=10)
    if not body or len(body) < 40:
        return None, [], []

    extra_mined = []
    if len(body) < 400_000:
        for m in re.findall(r"""https://(?:raw\.githubusercontent\.com|gitlab\.com|codeberg\.org|cdn\.jsdelivr\.net/gh)[^\s"'<>`]+""", body):
            norm = normalize_raw_url(m)
            if norm and norm != url and _is_subscription_like_url(norm):
                extra_mined.append((norm, hint_cat, f"mined:{origin[:32]}"))

    uris = extract_all_uris(body)
    if len(uris) < MIN_SECURE_CONFIGS:
        return None, extra_mined[:4], []

    secure_uris = []
    seen_ep = set()
    subnets = set()
    novel = 0
    modern_cnt = 0

    for u in uris[:500]:
        ep = endpoint_of(u)
        if not ep or ep in seen_ep:
            continue
        seen_ep.add(ep)
        if not is_secure(u):
            continue
        secure_uris.append(u)
        subnets.add(subnet24(ep[0]))
        if ep not in existing_eps:
            novel += 1
        low = u.lower()
        if "security=reality" in low or "type=xhttp" in low or "type=splithttp" in low or low.startswith("trojan://"):
            modern_cnt += 1

    if len(secure_uris) < MIN_SECURE_CONFIGS or len(subnets) < MIN_UNIQUE_SUBNETS:
        return None, extra_mined[:4], []

    sample = secure_uris if len(secure_uris) <= PROBE_SAMPLE_SIZE else random.sample(secure_uris, PROBE_SAMPLE_SIZE)
    with ThreadPoolExecutor(min(24, len(sample))) as ex:
        rtts = [r for r in ex.map(tcp_probe_rtt, sample) if r is not None]

    alive_rate = round(len(rtts) / float(len(sample)), 3)
    median_rtt = int(statistics.median(rtts)) if rtts else 9999
    novelty_ratio = round(novel / float(len(secure_uris)), 3)

    if alive_rate < MIN_ALIVE_RATE or median_rtt > MAX_MEDIAN_RTT_MS:
        return None, extra_mined[:4], []

    speed_pts = max(0.0, (500.0 - median_rtt) / 20.0)
    alive_pts = alive_rate * 45.0
    novel_pts = novelty_ratio * 15.0
    modern_pts = min(15.0, (modern_cnt / float(len(secure_uris))) * 20.0)
    score = round(min(99.0, 15.0 + speed_pts + alive_pts + novel_pts + modern_pts), 1)

    cat = classify_category(url, hint_cat, secure_uris)
    # Only register raw/plain-compatible URLs into update.py directly (YAML/JSON configs go into daily_feeds/*.txt!)
    is_yaml_or_json = url.lower().endswith((".yaml", ".yml", ".json")) or ("proxies:" in body[:600]) or ('"outbounds"' in body[:600])
    result = {
        "url": url,
        "repo": origin,
        "category": cat,
        "found": len(secure_uris),
        "unique_subnets": len(subnets),
        "alive_rate": alive_rate,
        "median_rtt_ms": median_rtt,
        "novelty_ratio": novelty_ratio,
        "score": score,
        "register_direct": not is_yaml_or_json,
    }
    return result, extra_mined[:4], secure_uris[:180]


def evaluate_tg_channel(ch):
    body = html.unescape(http_get(f"https://t.me/s/{ch}", timeout=9))
    if not body:
        return None
    blocks = re.split(r'class="tgme_widget_message_wrap', body)
    fresh_uris = []
    all_uris = []
    for blk in reversed(blocks):
        uris = [u for u in extract_all_uris(blk) if is_secure(u)]
        if not uris:
            continue
        all_uris.extend(uris)
        tm = re.search(r'<time[^>]+datetime="([^"]+)"', blk)
        if tm:
            try:
                dt = datetime.datetime.fromisoformat(tm.group(1).replace("Z", "+00:00"))
                if (NOW - dt.timestamp()) <= 48 * 3600:
                    fresh_uris.extend(uris)
            except Exception:
                pass

    pool = fresh_uris if len(fresh_uris) >= 5 else all_uris
    if len(pool) < 6:
        return None

    sample = pool[:16]
    with ThreadPoolExecutor(min(16, len(sample))) as ex:
        rtts = [r for r in ex.map(tcp_probe_rtt, sample) if r is not None]
    alive_rate = round(len(rtts) / float(len(sample)), 3)
    if alive_rate < 0.20:
        return None

    score = round(min(96.0, 45.0 + alive_rate * 40.0 + (10.0 if fresh_uris else 0.0)), 1)
    return {"channel": ch, "found": len(pool), "fresh_48h": len(fresh_uris), "alive_rate": alive_rate, "score": score}


def build_and_export_daily_banks(raw_pools):
    """
    Takes all configs scraped from public websites, Clash YAML, Sing-box JSON, evergreen mirrors & TG,
    deduplicates by (host, port) with /24 subnet diversity, TCP-probes them in parallel,
    balances modern protocols (Reality/XHTTP/gRPC/Trojan), and writes `daily_feeds/*.txt`.
    """
    os.makedirs(DAILY_FEEDS_DIR, exist_ok=True)
    priority_order = ["vless_reality", "vless_xhttp", "vless_grpc", "trojan", "vless_ws", "vmess", "ss", "vless_other", "other"]

    # Classify unlabeled general configs by country/tag hints to enrich gaming & US pools
    for u in raw_pools["general"]:
        frag = urllib.parse.unquote(u.split("#", 1)[1]) if "#" in u else ""
        if US_HINT_RE.search(frag):
            raw_pools["us"].append(u)
        elif EU_GAMING_RE.search(frag):
            raw_pools["gaming"].append(u)

    # Deduplicate + security filter + /24 subnet cap across pools before TCP probing
    candidate_map = {}  # uri -> set(categories)
    seen_ep = {}        # ep -> uri
    subnet_counts = defaultdict(int)

    for cat in ("iran", "gaming", "us", "general"):
        cap_cands = EXPORT_CAPS[cat] * 2
        taken = 0
        for u in raw_pools[cat]:
            if taken >= cap_cands:
                break
            ep = endpoint_of(u)
            if not ep or not is_secure(u):
                continue
            if ep in seen_ep:
                candidate_map[seen_ep[ep]].add(cat)
                continue
            sub = subnet24(ep[0])
            if subnet_counts[sub] >= 3:
                continue
            subnet_counts[sub] += 1
            seen_ep[ep] = u
            candidate_map[u] = {cat}
            taken += 1

    all_cands = list(candidate_map.keys())
    # Keep total TCP probes bounded (~2600 max) so workflow always completes fast
    if len(all_cands) > 2600:
        # Prioritize modern protocols first
        all_cands.sort(key=lambda u: priority_order.index(classify_bucket(u)) if classify_bucket(u) in priority_order else 99)
        all_cands = all_cands[:2600]

    print(f"[Daily Bank] TCP-probing {len(all_cands)} unique secure configs from websites + Clash/Sing-box + mirrors...")
    with ThreadPoolExecutor(160) as ex:
        rtt_results = dict(zip(all_cands, ex.map(tcp_probe_rtt, all_cands)))

    export_counts = {}
    for cat in ("iran", "gaming", "us", "general"):
        alive_uris = [
            (rtt_results[u], u)
            for u in all_cands
            if cat in candidate_map.get(u, ()) and rtt_results.get(u) is not None and rtt_results[u] <= 600.0
        ]
        # Bonus for Reality/XHTTP/Trojan in sorting
        def rank_key(pair):
            rtt, u = pair
            low = u.lower()
            bonus = 0.0
            if "security=reality" in low:
                bonus -= 45.0
            elif "type=xhttp" in low or "type=splithttp" in low:
                bonus -= 35.0
            elif low.startswith("trojan://") or "type=grpc" in low:
                bonus -= 20.0
            return rtt + bonus

        alive_uris.sort(key=rank_key)

        # Protocol-balanced interleaving
        buckets = defaultdict(list)
        for _, u in alive_uris:
            buckets[classify_bucket(u)].append(u)
        ordered = []
        max_b = max((len(v) for v in buckets.values()), default=0)
        for i in range(max_b):
            for b in priority_order:
                if i < len(buckets[b]):
                    ordered.append(buckets[b][i])
                    if len(ordered) >= EXPORT_CAPS[cat]:
                        break
            if len(ordered) >= EXPORT_CAPS[cat]:
                break

        out_path = os.path.join(DAILY_FEEDS_DIR, f"{cat}.txt")
        # Only overwrite if we got healthy live configs (prevent wiping on transient outage)
        if len(ordered) >= 15 or not os.path.exists(out_path):
            with open(out_path, "w", encoding="utf-8") as f:
                f.write("\n".join(ordered) + ("\n" if ordered else ""))
        export_counts[cat] = len(ordered)
        print(f"  📦 {out_path}: {len(ordered)} live verified configs")

    return export_counts


def load_discovered():
    if os.path.exists(DISCOVERY_FILE):
        try:
            with open(DISCOVERY_FILE, encoding="utf-8") as f:
                d = json.load(f)
                if isinstance(d, dict):
                    d.setdefault("urls", {})
                    d.setdefault("channels", {})
                    d.setdefault("source_scores", {})
                    d.setdefault("scan_cycle", 0)
                    return d
        except Exception:
            pass
    return {"last_scan": 0, "scan_cycle": 0, "urls": {}, "channels": {}, "source_scores": {}}


def load_existing_endpoints():
    eps = set()
    if os.path.exists(DATA_FILE):
        try:
            with open(DATA_FILE, encoding="utf-8") as f:
                data = json.load(f)
            for key in ("fast_lane", "recent", "gaming", "backup_1000"):
                for u in data.get(key, []):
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
    return eps


def parse_manual_sources():
    manual_lines = []
    manual_urls = set()
    manual_tgs = set()
    if not os.path.exists(SOURCES_FILE):
        return manual_lines, manual_urls, manual_tgs

    in_auto = False
    with open(SOURCES_FILE, encoding="utf-8") as f:
        for raw in f:
            stripped = raw.strip()
            if stripped == AUTO_START_MARK:
                in_auto = True
                continue
            if stripped == AUTO_END_MARK:
                in_auto = False
                continue
            if in_auto:
                continue
            manual_lines.append(raw.rstrip("\n"))
            if not stripped or stripped.startswith("#"):
                continue
            if stripped.upper().startswith("TG:"):
                manual_tgs.add(stripped[3:].strip().lstrip("@").lower())
            elif stripped.upper().startswith("IRAN:"):
                manual_urls.add(stripped[5:].strip())
            elif stripped.upper().startswith("US:"):
                manual_urls.add(stripped[3:].strip())
            elif stripped.upper().startswith("GAME:"):
                manual_urls.add(stripped[5:].strip())
            elif stripped.startswith("https://"):
                manual_urls.add(stripped)
    return manual_lines, manual_urls, manual_tgs


def refresh_stale_existing(disc):
    pruned_urls = []
    oldest_urls = sorted(disc["urls"].items(), key=lambda kv: kv[1].get("last_ok", 0))[:18]

    def check_u(kv):
        u, _ = kv
        body = http_get(u, timeout=8)
        cnt = len([c for c in extract_all_uris(body) if is_secure(c)]) if body else 0
        return u, cnt

    with ThreadPoolExecutor(12) as ex:
        for u, cnt in ex.map(check_u, oldest_urls):
            meta = disc["urls"].get(u)
            if not meta:
                continue
            if cnt >= 6:
                meta["fails"] = 0
                meta["found"] = cnt
                meta["last_ok"] = int(NOW)
            else:
                meta["fails"] = int(meta.get("fails", 0)) + 1
                meta["score"] = round(max(10.0, float(meta.get("score", 50.0)) * 0.72), 1)
                if meta["fails"] >= 3:
                    disc["urls"].pop(u, None)
                    pruned_urls.append(u)

    pruned_chs = []
    oldest_chs = sorted(disc["channels"].items(), key=lambda kv: kv[1].get("last_ok", 0))[:8]
    for ch, meta in oldest_chs:
        body = html.unescape(http_get(f"https://t.me/s/{ch}", timeout=8))
        cnt = len(extract_all_uris(body)) if body else 0
        if cnt >= 4:
            meta["fails"] = 0
            meta["found"] = cnt
            meta["last_ok"] = int(NOW)
        else:
            meta["fails"] = int(meta.get("fails", 0)) + 1
            if meta["fails"] >= 3:
                disc["channels"].pop(ch, None)
                pruned_chs.append(ch)

    return pruned_urls, pruned_chs


def sync_sources_txt(disc):
    """Updates ONLY the fenced auto-managed block in sources.txt, keeping manual lines untouched."""
    manual_lines, manual_urls, manual_tgs = parse_manual_sources()

    # Self-hosted daily verified mirrors (contain all scraped web, Clash YAML & Sing-box configs!)
    raw_base = f"https://raw.githubusercontent.com/{GH_REPO}/{GH_BRANCH}/{DAILY_FEEDS_DIR}"
    self_daily_urls = {
        "iran": f"{raw_base}/iran.txt",
        "us": f"{raw_base}/us.txt",
        "gaming": f"{raw_base}/gaming.txt",
        "general": f"{raw_base}/general.txt",
    }

    healthy = [
        (u, meta)
        for u, meta in disc.get("urls", {}).items()
        if meta.get("fails", 0) == 0
        and u not in manual_urls
        and u not in self_daily_urls.values()
        and not u.lower().endswith((".yaml", ".yml", ".json"))
        and float(meta.get("score", 0)) >= 58.0
    ]
    healthy.sort(key=lambda kv: (-float(kv[1].get("score", 0)), -kv[1].get("last_ok", 0)))

    buckets = {"iran": [], "us": [], "gaming": [], "general": []}
    caps = {"iran": 22, "us": 18, "gaming": 18, "general": 40}
    for u, meta in healthy:
        cat = str(meta.get("category", "general")).lower()
        if cat not in buckets:
            cat = "general"
        if len(buckets[cat]) < caps[cat]:
            buckets[cat].append(u)

    healthy_tgs = [
        (ch, meta)
        for ch, meta in disc.get("channels", {}).items()
        if meta.get("fails", 0) == 0 and ch.lower() not in manual_tgs and float(meta.get("score", 0)) >= 55.0
    ]
    healthy_tgs.sort(key=lambda kv: (-float(kv[1].get("score", 0)), -kv[1].get("last_ok", 0)))
    top_tgs = [ch for ch, _ in healthy_tgs[:18]]

    auto_block = [
        "",
        AUTO_START_MARK,
        f"# آخرین بروزرسانی خودکار روزانه (وبسایت‌های معتبر + Clash/Sing-box + خزنده): {TODAY_UTC}",
        "# --- مخازن تجمیعی و تست‌شده روزانه از وبسایت‌های معتبر جهانی ---",
        f"IRAN:{self_daily_urls['iran']}",
        f"US:{self_daily_urls['us']}",
        f"GAME:{self_daily_urls['gaming']}",
        self_daily_urls["general"],
    ]
    if buckets["iran"]:
        auto_block.append("# --- منابع تازه روزانه ایران ---")
        auto_block.extend(f"IRAN:{u}" for u in buckets["iran"])
    if buckets["us"]:
        auto_block.append("# --- منابع تازه روزانه آمریکا (AI) ---")
        auto_block.extend(f"US:{u}" for u in buckets["us"])
    if buckets["gaming"]:
        auto_block.append("# --- منابع تازه روزانه گیمینگ اروپا ---")
        auto_block.extend(f"GAME:{u}" for u in buckets["gaming"])
    if buckets["general"]:
        auto_block.append("# --- منابع تازه روزانه عمومی ---")
        auto_block.extend(buckets["general"])
    if top_tgs:
        auto_block.append("# --- کانال‌های تازه روزانه تلگرام ---")
        auto_block.extend(f"TG:{ch}" for ch in top_tgs)
    auto_block.append(AUTO_END_MARK)

    while manual_lines and not manual_lines[-1].strip():
        manual_lines.pop()

    with open(SOURCES_FILE, "w", encoding="utf-8") as f:
        f.write("\n".join(manual_lines + auto_block) + "\n")

    return sum(len(v) for v in buckets.values()) + 4, len(top_tgs)


def main():
    print(f"=== [HUTAN v32 Super Daily Harvester] Started at {TODAY_UTC} ===")
    disc = load_discovered()
    existing_eps = load_existing_endpoints()

    cycle = int(disc.get("daily_harvester_cycle", 0))
    disc["daily_harvester_cycle"] = cycle + 1

    raw_pools = {"iran": [], "gaming": [], "us": [], "general": []}
    web_stats = []

    # 1. Sync Worker AI-approved sources if configured
    worker_pulled = 0
    if WORKER_URL.startswith("https://"):
        raw_w = http_get(f"{WORKER_URL}/ai-sources", timeout=9)
        if raw_w:
            try:
                w_doc = json.loads(raw_w)
                for item in w_doc.get("sources", []):
                    su = normalize_raw_url(item.get("url", ""))
                    if su and su not in disc["urls"]:
                        disc["urls"][su] = {
                            "repo": "worker_ai_scout",
                            "found": int(item.get("secureCount", 15)),
                            "added_at": int(NOW),
                            "last_ok": int(NOW),
                            "fails": 0,
                            "score": max(65.0, float(item.get("confidence", 72))),
                            "category": str(item.get("category", "general")).lower(),
                            "added_by": "daily_harvester_worker_sync",
                        }
                        worker_pulled += 1
            except Exception:
                pass

    # 2. ENGINE 1A: Crawl long-standing public free VPN websites & daily blogs
    print(f"[Engine 1A] Crawling {len(PUBLIC_FREE_WEBSITES)} long-standing public free VPN websites...")
    web_discovered_subs = []
    with ThreadPoolExecutor(6) as ex:
        for res in ex.map(scrape_public_website, PUBLIC_FREE_WEBSITES):
            cnt = len(res["uris"])
            if cnt > 0 or res["sub_urls"]:
                web_stats.append({"site": res["site"], "extracted": cnt, "sub_links": len(res["sub_urls"])})
                print(f"  🌐 {res['site']} -> {cnt} configs | {len(res['sub_urls'])} sub links")
                raw_pools[res["hint_cat"]].extend(res["uris"])
                for su in res["sub_urls"]:
                    web_discovered_subs.append((su, res["hint_cat"], f"website:{urllib.parse.urlsplit(res['site']).netloc}"))

    # 3. ENGINE 1B: Pull evergreen high-trust public mirrors (including Clash YAML & multi-site crawlers)
    print(f"[Engine 1B] Pulling {len(EVERGREEN_FEEDS)} evergreen high-trust mirrors...")
    with ThreadPoolExecutor(16) as ex:
        for hint_cat, url, uris in ex.map(fetch_evergreen_feed, EVERGREEN_FEEDS):
            if uris:
                raw_pools[hint_cat].extend(uris[:260])

    # 4. Self-heal & prune stale sources in discovered_sources.json
    pruned_urls, pruned_chs = refresh_stale_existing(disc)
    known_urls = set(disc["urls"].keys())
    known_repos = {github_repo_of(u) for u in known_urls if github_repo_of(u)}

    # 5. ENGINES 3, 4, 5: Meta-directories + GitHub/GitLab/Codeberg/Gists + Telegram Graph
    meta_cands = mine_meta_directories()
    gh_cands = hunt_github_repos(cycle, known_repos)
    alt_cands = hunt_gitlab_codeberg_gists()
    tg_mined_urls, tg_new_channels, direct_tg_uris = hunt_telegram_graph(disc["channels"].keys())
    raw_pools["general"].extend(direct_tg_uris)

    raw_pool = []
    seen_c = set(known_urls)
    for u, cat, origin in web_discovered_subs + meta_cands + gh_cands + tg_mined_urls + alt_cands:
        norm = normalize_raw_url(u) or (u if _is_subscription_like_url(u) else None)
        if norm and norm not in seen_c:
            seen_c.add(norm)
            raw_pool.append((norm, cat, origin))

    random.shuffle(raw_pool)
    print(f"[Engines 3-5] Verifying {min(len(raw_pool), MAX_URL_CANDIDATES)} new URL candidates + {len(tg_new_channels)} TG channels...")

    verified_urls = []
    secondary_mined = []
    batch = raw_pool[:MAX_URL_CANDIDATES]
    with ThreadPoolExecutor(8) as ex:
        for res, extras, harvested_uris in ex.map(lambda it: evaluate_url_candidate(it, existing_eps), batch):
            if res:
                verified_urls.append(res)
                raw_pools[res["category"]].extend(harvested_uris)
                print(
                    f"  ✅ [{res['category']}] {res['url'][:72]} | "
                    f"{res['found']} sec | {int(res['alive_rate']*100)}% alive | {res['median_rtt_ms']}ms | score {res['score']}"
                )
            for ex_item in extras:
                if ex_item[0] not in seen_c:
                    seen_c.add(ex_item[0])
                    secondary_mined.append(ex_item)

    if secondary_mined:
        with ThreadPoolExecutor(6) as ex:
            for res, _, harvested_uris in ex.map(lambda it: evaluate_url_candidate(it, existing_eps), secondary_mined[:15]):
                if res:
                    verified_urls.append(res)
                    raw_pools[res["category"]].extend(harvested_uris)

    verified_tgs = []
    if tg_new_channels:
        with ThreadPoolExecutor(6) as ex:
            for res in ex.map(evaluate_tg_channel, tg_new_channels):
                if res:
                    verified_tgs.append(res)
                    print(f"  ✅ [TG] @{res['channel']} | {res['found']} configs | {int(res['alive_rate']*100)}% alive")

    # 6. ENGINE 6: Export TCP-verified daily banks (`daily_feeds/*.txt`)
    export_counts = build_and_export_daily_banks(raw_pools)

    # 7. Merge verified direct-raw sources into discovered_sources.json
    scores_dict = disc.setdefault("source_scores", {})
    for v in verified_urls:
        if not v.get("register_direct", True):
            continue
        u = v["url"]
        disc["urls"][u] = {
            "repo": v["repo"],
            "found": v["found"],
            "added_at": int(NOW),
            "last_ok": int(NOW),
            "fails": 0,
            "score": v["score"],
            "category": v["category"],
            "added_by": "daily_harvester_v32",
            "alive_rate": v["alive_rate"],
            "median_rtt_ms": v["median_rtt_ms"],
        }
        scores_dict[u] = v["score"]

    for t in verified_tgs:
        ch = t["channel"]
        disc["channels"][ch] = {
            "found": t["found"],
            "added_at": int(NOW),
            "last_ok": int(NOW),
            "fails": 0,
            "score": t["score"],
        }

    if len(disc["urls"]) > MAX_DISCOVERED_URLS:
        kept_u = sorted(
            disc["urls"].items(),
            key=lambda kv: (kv[1].get("fails", 0), -float(kv[1].get("score", 50.0)), -kv[1].get("last_ok", 0)),
        )[:MAX_DISCOVERED_URLS]
        disc["urls"] = dict(kept_u)

    if len(disc["channels"]) > MAX_DISCOVERED_CHANNELS:
        kept_c = sorted(
            disc["channels"].items(),
            key=lambda kv: (kv[1].get("fails", 0), -float(kv[1].get("score", 50.0)), -kv[1].get("last_ok", 0)),
        )[:MAX_DISCOVERED_CHANNELS]
        disc["channels"] = dict(kept_c)

    disc["last_daily_harvest"] = int(NOW)
    with open(DISCOVERY_FILE, "w", encoding="utf-8") as f:
        json.dump(disc, f, ensure_ascii=False, indent=2)

    # 8. Sync sources.txt auto-managed section (including daily_feeds/*.txt)
    synced_urls_cnt, synced_tgs_cnt = sync_sources_txt(disc)

    total_exported = sum(export_counts.values())
    report = {
        "run_at_utc": TODAY_UTC,
        "version": "v32-super-harvester",
        "cycle": cycle + 1,
        "worker_ai_synced": worker_pulled,
        "public_websites_active": len(web_stats),
        "public_websites_detail": web_stats,
        "daily_feeds_exported": export_counts,
        "daily_feeds_total_live": total_exported,
        "candidates_checked": len(batch) + min(15, len(secondary_mined)),
        "new_urls_approved": len(verified_urls),
        "new_tg_channels_approved": len(verified_tgs),
        "pruned_dead_urls": len(pruned_urls),
        "pruned_dead_channels": len(pruned_chs),
        "total_active_urls": len(disc["urls"]),
        "total_active_channels": len(disc["channels"]),
        "sources_txt_auto_urls": synced_urls_cnt,
        "sources_txt_auto_channels": synced_tgs_cnt,
        "summary_fa": (
            f"برداشت روزانه پیشرفته موفق: {total_exported} سرور زنده و تست‌شده از {len(web_stats)} وبسایت معتبر و مخازن کلیدی استخراج شد "
            f"(ایران {export_counts['iran']}، گیمینگ {export_counts['gaming']}، آمریکا {export_counts['us']}، عمومی {export_counts['general']}) | "
            f"+{len(verified_urls)} منبع جدید و +{len(verified_tgs)} کانال تلگرام تایید شد | {len(pruned_urls)} منبع مرده حذف شد."
        ),
        "top_added": sorted(verified_urls, key=lambda x: -x["score"])[:15],
        "added_channels": verified_tgs[:10],
    }
    with open(REPORT_FILE, "w", encoding="utf-8") as f:
        json.dump(report, f, ensure_ascii=False, indent=2)

    print(f"=== [Done] {report['summary_fa']} ===")


if __name__ == "__main__":
    main()
