# Upload Assistant © 2025 Audionut & wastaken7 — Licensed under UAPL v1.0
import hashlib
import re
from dataclasses import replace
from pathlib import Path
from typing import Any

from src.console import logger
from src.get_name import build_name_components
from src.languages import languages_manager
from src.meta import Meta
from src.trackers.common import Common
from src.trackers.naming import TmdbTvNaming, VideoNameRules, build_video_name
from src.trackers.UNIT3D import UNIT3D

# The fields of the site's upload form.
_UPLOAD_FIELDS = frozenset(
    {
        "name",
        "category_id",
        "type_id",
        "resolution_id",
        "tmdb",
        "imdb",
        "tvdb",
        "mal",
        "igdb",
        "season_number",
        "episode_number",
        "distributor_id",
        "region_id",
        "description",
        "mediainfo",
        "bdinfo",
        "keywords",
        "anonymous",
        "personal_release",
    }
)

# Full language name before the resolution for live-action releases without English audio, discs included;
# DVD sources keep their resolution and codec.
NAME_RULES = VideoNameRules(language_slot="before_resolution", disc_language=True, dvd_resolution=True, dvd_video_codec=True)
ANIME_NAME_RULES = replace(NAME_RULES, language_slot="")

# Audio tracks that name no language.
_NO_LANGUAGE = frozenset({"und", "undetermined", "zxx", "no linguistic content"})



def _nightbloom_section_has_english(report: str) -> bool:
    """Return True only if Audio or Text has a Language: English line."""
    section = ""
    for raw in report.splitlines():
        line = raw.strip()
        header = re.match(r"^(General|Video|Audio|Text)(?: #\d+)?$", line)
        if header:
            section = header.group(1)
            continue
        if section in {"Audio", "Text"} and re.match(r"^Language\s*:\s*English\b", line, re.IGNORECASE):
            return True
    return False


def _nightbloom_english(meta: Meta) -> bool:
    values = [*(getattr(meta, "audio_languages", None) or []), *(getattr(meta, "subtitle_languages", None) or [])]
    return any(str(value).strip().lower() == "english" for value in values)


class Nightbloom(TmdbTvNaming, UNIT3D):
    """Nightbloom (NIG) is a custom tracker with a UNIT3D-compatible API."""

    tracker = "NIGHTBLOOM"
    display_name = "Nightbloom"
    base_url = "https://nightbloom.cx"
    # EVO (WEB-DL only) and HiDt (DV only) are checked in get_additional_checks.
    banned_groups = (
        "0neshot",
        "3LT0N",
        "4K4U",
        "4yEo",
        "$andra",
        "[Oj]",
        "ADDICTION",
        "Alcaide_Kira",
        "AFG",
        "AkihitoSubs",
        "AniHLS",
        "Anime Time",
        "AnimeKaizoku",
        "ANimeRG",
        "AniURL",
        "AOC",
        "AR",
        "AROMA",
        "ASW",
        "aXXo",
        "BakedFish",
        "BANDOLEROS",
        "BigEasy",
        "BiTOR",
        "BlackTV",
        "BRrip",
        "BONE",
        "bonkai",
        "C4K",
        "CBB",
        "CherryBomB",
        "CINEMAXIS",
        "Cleo",
        "CM8",
        "CREATiVE24",
        "CrEwSaDe",
        "core",
        "CTFOH",
        "d3g",
        "D3US",
        "B3LLUM",
        "dAV1nci",
        "DB",
        "DDR",
        "DE3PM",
        "DeadFish",
        "DeeJayAhmed",
        "DNL",
        "DUMMESCHWEDEN",
        "DVL",
        "Edge",
        "ELiTE",
        "EMBER",
        "eSc",
        "EZTV",
        "FaNGDiNG0",
        "FGT",
        "fenix",
        "FUM",
        "FRDS",
        "FROZEN",
        "GalaxyRG",
        "GalaxyRG265",
        "GalaxyTV",
        "GERMini",
        "GRANiTEN",
        "Grym",
        "GrymLegacy",
        "HAiKU",
        "Hakata Ramen",
        "HD2DVD",
        "HDTime",
        "Hi10",
        "HiQVE",
        "iHYTECH",
        "INFINITY",
        "ION10",
        "iPlanet",
        "iPUNISHER",
        "Ironclad",
        "iVy",
        "JacobSwaggedUp",
        "JIVE",
        "Judas",
        "Kanjouteki",
        "KiNGDOM",
        "KONTRAST",
        "LAMA",
        "Leffe",
        "LiGaS",
        "LOAD",
        "Lootera",
        "LycanHD",
        "M@ni",
        "MeGusta",
        "MemDiggers",
        "MezRips",
        "mHD",
        "MiniFreeza",
        "MiniTheatre",
        "Mr.Deadpool",
        "mRS",
        "mSD",
        "NaNi",
        "NemDiggers",
        "neoHEVC",
        "NeXus",
        "NhaNc3",
        "nHD",
        "nikt0",
        "nSD",
        "NOIVTC",
        "NoobSubs",
        "NorTekst",
        "NORViNE",
        "OFT",
        "pahe.in",
        "PANDEMONiUM",
        "PiTBULL",
        "PlaySD",
        "playXD",
        "PRODJi",
        "ProRes",
        "project-gxs",
        "PSA",
        "QaS",
        "Ranger",
        "RAPiDCOWS",
        "RARBG",
        "Raze",
        "RCDiVX",
        "RDN",
        "Reaktor",
        "REsuRRecTioN",
        "Rifftrax",
        "RMTeam",
        "ROBOTS",
        "ROCKETRACCOON",
        "rubix",
        "SANTi",
        "SasukeducK",
        "ShAaNiG",
        "SHOWTiME",
        "SHUTTERSHIT",
        "Sicario",
        "SM737",
        "SOOSi",
        "SpaceFish",
        "SPASM",
        "SSA",
        "SUXWIC",
        "TBS",
        "Telly",
        "Tenrai-Sensei",
        "TERMiNAL",
        "TGx",
        "TGALAXY",
        "TM",
        "topaz",
        "TORRENTGALAXY",
        "ToVaR",
        "TOXVIO",
        "Trix",
        "TSP",
        "TSPxL",
        "TWA",
        "UnKn0wn",
        "URANiME",
        "UTOPIA",
        "UTR",
        "VipapkSudios",
        "ViSiON",
        "VXT",
        "WAF",
        "Wardevil",
        "Will1869",
        "WKS",
        "XM7X7",
        "x0r",
        "xRed",
        "XS",
        "YAWNTiC",
        "YAWNiX",
        "YakuboEncodes",
        "YIFY",
        "YOLAND",
        "youshikibi",
        "YTS",
        "YuiSubs",
        "ZKBL",
        "ZmN",
        "ZMNT",
    )
    id_url = f"{base_url}/api/torrents/"
    upload_url = f"{base_url}/api/torrents/upload"
    requests_url = f"{base_url}/api/requests/filter"
    search_url = f"{base_url}/api/torrents/filter"
    torrent_url = f"{base_url}/torrents/"
    supported_categories = ("MOVIE", "TV")
    tracker_urls = ("nightbloom.cx",)

    def __init__(self, config: dict[str, Any]) -> None:
        super().__init__(config, tracker_name=self.tracker)
        self.config = config
        self.common = Common(config)

    async def get_category_id(self, meta: Meta, category: str = "", reverse: bool = False, mapping_only: bool = False) -> dict[str, str]:
        category_id = {
            "MOVIE": "1",
            "TV": "2",
            "ANIME": "6",
        }
        if mapping_only:
            return category_id
        if reverse:
            return {v: k for k, v in category_id.items()}
        resolved = category or meta.category or ""
        if meta.anime and resolved == "TV":
            resolved = "ANIME"
        return {"category_id": category_id.get(resolved, "0")}

    async def get_name(self, meta: Meta) -> dict[str, str]:
        if meta.manual_name is not None:
            return {"name": meta.manual_name.strip()}

        components = build_name_components(meta)
        if meta.category == "TV":
            title = await self._tmdb_en_title(meta)
            aka = "" if meta.no_aka else self._localized_aka(meta, title)
            components = replace(components, title=title, alt_title=aka)
        components = replace(components, audio=await self._audio(meta, components.audio))
        if components.source == "Blu-ray":
            components = replace(components, source="BluRay")
        if not components.tag.strip("- "):
            components = replace(components, tag="-NoGrp")

        rules = ANIME_NAME_RULES if meta.anime else NAME_RULES
        name = await build_video_name(meta, rules, self.tracker, components)
        return {"name": name} if name else await super().get_name(meta)

    async def _audio_languages(self, meta: Meta) -> list[str]:
        if not meta.language_checked:
            await languages_manager.process_desc_language(meta, tracker=self.tracker)
        return [str(language) for language in meta.audio_languages or []]

    async def _audio(self, meta: Meta, audio: str) -> str:
        """Dual-Audio is English plus one other language, three or more languages are MULTi."""
        label, _, codec = audio.partition(" ")
        if not codec:
            return audio
        if label == "MULTI":
            return f"MULTi {codec}"
        if label == "Dubbed":
            return codec
        if label == "Dual-Audio":
            languages = await self._audio_languages(meta)
            if languages and not await languages_manager.has_english_language(languages):
                return codec
        elif meta.is_disc and not meta.no_dual:
            # Full-disc audio comes without a label.
            languages = list({language.strip().casefold() for language in await self._audio_languages(meta)} - _NO_LANGUAGE)
            if len(languages) >= 3:
                return f"MULTi {audio}"
            if len(languages) == 2 and await languages_manager.has_english_language(languages):
                return f"Dual-Audio {audio}"
        return audio

    async def get_additional_checks(self, meta: Meta) -> bool:
        group = str(meta.tag or "").lstrip("-").strip().casefold()
        if group == "evo" and meta.type != "WEBDL":
            logger.info(f"{self.tracker}: [bold red]only allows EVO releases when they are WEB-DLs. Skipping upload.")
            return False
        if group == "hidt" and "DV" in str(meta.hdr or "").split():
            logger.info(f"{self.tracker}: [bold red]does not allow HiDt releases with Dolby Vision. Skipping upload.")
            return False

        if meta.category in ("MOVIE", "TV"):
            audio_languages = await self._audio_languages(meta)
            subtitles = meta.subtitle_languages or []
            subtitle_languages = [subtitles] if isinstance(subtitles, str) else [str(language) for language in subtitles]
            if audio_languages and not (await languages_manager.has_english_language(audio_languages) or await languages_manager.has_english_language(subtitle_languages)):
                logger.info(f"{self.tracker}: [bold red]requires English audio or English subtitles. Skipping upload.")
                return False

        return True

    async def get_mediainfo(self, meta: Meta) -> dict[str, str]:
        # Nightbloom requires the full MediaInfo (with General/Unique ID) even
        # for disc-based releases; UNIT3D's default sends an empty string there.
        path = Path(meta.base_dir) / "tmp" / str(meta.uuid) / "MEDIAINFO_CLEANPATH.txt"
        try:
            report = path.read_text(encoding="utf-8")
        except OSError:
            return await super().get_mediainfo(meta)
        if _nightbloom_english(meta) and not _nightbloom_section_has_english(report):
            # Trust UA's inferred English and tag the Audio section of the
            # report only; never modify the video/torrent.
            report = re.sub(
                r"(?mi)^(Audio(?: #\d+)?)\s*$",
                r"\1\nLanguage                                 : English",
                report,
                count=1,
            )
            json_path = Path(meta.base_dir) / "tmp" / str(meta.uuid) / "MediaInfo.json"
            try:
                import json as _json
                data = _json.loads(json_path.read_text(encoding="utf-8"))
                for track in data.get("media", {}).get("track", []):
                    if track.get("@type") == "Audio" and not track.get("Language"):
                        track["Language"] = "English"
                        break
                json_path.write_text(_json.dumps(data, indent=4), encoding="utf-8")
            except (OSError, ValueError, TypeError):
                pass
        if "Unique ID" not in report and "UniqueID" not in report:
            # Some containers do not expose a General Unique ID, but Nightbloom
            # requires one. Derive a stable identifier without touching the file.
            seed = str(getattr(meta, "infohash", "") or "")
            if not seed and meta.filelist:
                source = Path(str(meta.filelist[0]))
                try:
                    stat = source.stat()
                    seed = f"{source.name}|{stat.st_size}|{stat.st_mtime_ns}"
                except OSError:
                    seed = source.name
            unique_id = hashlib.sha256(seed.encode("utf-8")).hexdigest()[:32]
            report = re.sub(
                r"(?i)(^General\s*\n)",
                r"\1Unique ID                              : " + unique_id + "\n",
                report,
                count=1,
            )
        return {"mediainfo": report}

    async def _detect_service_from_nfo(self, meta: Meta) -> None:
        """Fill meta.service from a sidecar .nfo when the filename states none."""
        texts: list[str] = []
        for attr in ("description_nfo_content", "description_file_content"):
            value = getattr(meta, attr, "")
            if isinstance(value, str) and value.strip():
                texts.append(value)
        dirs: list[Path] = []
        if meta.path:
            root = Path(str(meta.path))
            dirs.append(root if root.is_dir() else root.parent)
        for item in meta.filelist or []:
            parent = Path(str(item)).parent
            if parent not in dirs:
                dirs.append(parent)
        candidates: list[Path] = []
        for directory in dirs:
            try:
                entries = list(directory.iterdir())
            except OSError:
                continue
            for entry in entries:
                if entry.is_file() and entry.suffix.casefold() == ".nfo" and entry.stat().st_size <= 2_000_000:
                    candidates.append(entry)
        scene_nfo = getattr(meta, "scene_nfo_file", None)
        if scene_nfo:
            candidates.insert(0, Path(str(scene_nfo)))
        for candidate in candidates:
            try:
                texts.append(candidate.read_text(encoding="utf-8", errors="replace"))
            except OSError:
                continue
        if not texts:
            return
        from src.nfo import parse_nfo_streaming_service
        from src.region import get_service

        services = await get_service(get_services_only=True)
        if not isinstance(services, dict):
            return
        for content in texts:
            parsed = parse_nfo_streaming_service(content, services)
            if parsed:
                _source, code, name = parsed
                meta.service = code
                meta.service_longname = name
                return

    @staticmethod
    def _with_service_note(meta: Meta, description: str) -> str:
        if meta.type not in ("WEBDL", "WEBRIP") or (meta.service or "").strip():
            return description
        if "service not stated in source" in description.casefold():
            return description
        return description.rstrip() + "\n\nservice not stated in source"

    async def get_data(self, meta: Meta, preview: bool = False) -> dict[str, str]:
        if meta.type in ("WEBDL", "WEBRIP") and not (meta.service or "").strip():
            await self._detect_service_from_nfo(meta)
        data = await super().get_data(meta, preview=preview)
        data = {key: value for key, value in data.items() if key in _UPLOAD_FIELDS}
        if isinstance(data.get("description"), str) and data["description"]:
            data["description"] = self._with_service_note(meta, data["description"])
        return data
