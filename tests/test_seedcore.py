# ruff: noqa: S101
"""SeedCore tracker tests."""

import asyncio
import json
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest

from src.meta import Meta
from src.slot_rules.models import Verdict
from src.slot_rules.registry import evaluate_slots
from src.slot_rules.trackers.seedcore import SLOT_DECISION_KEY, site_decision
from src.trackers.UNIT3D import UNIT3D
from src.trackers.UNIT3D.api_helpers import reset_unsupported_slot_urls
from src.trackers.UNIT3D.seedcore import SeedCore
from src.trackersetup import TrackerSetup, tracker_class_map


@pytest.fixture(autouse=True)
def _reset_unsupported_slot_urls() -> Iterator[None]:
    reset_unsupported_slot_urls()
    yield
    reset_unsupported_slot_urls()


def tracker(**options: Any) -> SeedCore:
    return SeedCore({"DEFAULT": {}, "TRACKERS": {"SEEDCORE": {"api_key": "test-key", **options}}})


def video(**fields: Any) -> Meta:
    """A checked release: English audio and no subtitles unless the test says otherwise."""
    values: dict[str, Any] = {"category": "MOVIE", "resolution": "1080p", "type": "WEBDL", "language_checked": True, "audio_languages": ["English"], "subtitle_languages": []}
    values.update(fields)
    return Meta(**values)


def type_id(meta: Meta) -> str:
    return asyncio.run(tracker().get_type_id(meta))["type_id"]


def name(meta: Meta) -> str:
    return asyncio.run(tracker().get_name(meta))["name"]


def test_registered_under_its_full_name_and_sc_alias():
    assert tracker_class_map["SEEDCORE"] is SeedCore
    assert SeedCore.display_name == "SeedCore"
    assert Meta().canonical_tracker_name("sc") == "SEEDCORE"


@pytest.mark.parametrize(
    ("fields", "expected"),
    [
        ({}, "12"),
        ({"subtitle_languages": ["Romanian"]}, "13"),
        ({"audio_languages": ["English", "Romanian"]}, "13"),
        ({"resolution": "720p"}, "12"),
        ({"resolution": "2160p"}, "20"),
        ({"resolution": "2160p", "subtitle_languages": ["Romanian"]}, "19"),
        ({"resolution": "576p", "sd": 1}, "10"),
        ({"resolution": "480p", "subtitle_languages": ["ro"]}, "11"),
        ({"is_disc": "DVD", "type": "DISC", "resolution": "480i"}, "14"),
        ({"is_disc": "DVD", "type": "DISC", "resolution": "576i", "audio_languages": ["Romanian"]}, "15"),
        ({"is_disc": "BDMV", "type": "DISC"}, "16"),
        ({"is_disc": "BDMV", "type": "DISC", "resolution": "2160p", "subtitle_languages": ["Romanian"]}, "17"),
        ({"origin_country": ["RO"], "audio_languages": ["Romanian"]}, "18"),
        ({"production_countries": [{"iso_3166_1": "FR"}, {"iso_3166_1": "RO"}]}, "18"),
        ({"anime": True, "genres": ["Animation"]}, "35"),
        ({"genres": ["Animation", "Family"]}, "34"),
        ({"genres": "Documentary, History"}, "42"),
        ({"basename_no_ext": "Planet.Earth.Docu.2006.1080p.BluRay.x264-GRP", "subtitle_languages": ["Romanian"]}, "43"),
        ({"basename_no_ext": "Undocumented.2010.1080p.BluRay.x264-GRP"}, "12"),
    ],
)
def test_movie_type_ids(fields, expected):
    assert type_id(video(**fields)) == expected


@pytest.mark.parametrize(
    ("fields", "expected"),
    [
        ({"tv_pack": True}, "21"),
        ({"tv_pack": True, "subtitle_languages": ["Romanian"]}, "22"),
        ({"episode": "E04"}, "25"),
        ({"episode": "E04", "resolution": "2160p"}, "25"),
        ({"episode": "E04", "audio_languages": ["Romanian"]}, "26"),
        ({"episode": "E04", "resolution": "480p", "sd": 1}, "23"),
        ({"episode": "E04", "resolution": "576p", "sd": 1, "subtitle_languages": ["Romanian"]}, "24"),
        ({"tv_pack": True, "origin_country": ["RO"]}, "27"),
        ({"tv_pack": True, "is_disc": "BDMV", "type": "DISC"}, "21"),
    ],
)
def test_tv_type_ids(fields, expected):
    assert type_id(video(category="TV", season="S01", **fields)) == expected


@pytest.mark.parametrize(("category", "expected"), [("MOVIE", "1"), ("TV", "2")])
def test_category_ids(category, expected):
    assert asyncio.run(tracker().get_category_id(video(category=category)))["category_id"] == expected


@pytest.mark.parametrize(("resolution", "expected"), [("2160p", "2"), ("1080p", "3"), ("1080i", "4"), ("720p", "5"), ("576p", "6"), ("480p", "8"), ("OTHER", "10")])
def test_resolution_ids(resolution, expected):
    assert asyncio.run(tracker().get_resolution_id(video(resolution=resolution)))["resolution_id"] == expected


@pytest.mark.parametrize(
    ("fields", "expected"),
    [
        (
            {"basename_no_ext": "Gladiator.II.2024.2160p.AMZN.WEB-DL.DDP5.1.H.265-FLUX", "tag": "-FLUX"},
            "Gladiator.II.2024.2160p.AMZN.WEB-DL.DDP5.1.H.265-FLUX",
        ),
        (
            {"basename_no_ext": "Gladiator II 2024 2160p AMZN WEB-DL DDP5.1 H.265 - FLUX", "tag": "-FLUX"},
            "Gladiator.II.2024.2160p.AMZN.WEB-DL.DDP5.1.H.265-FLUX",
        ),
        (
            {"scene_name": "Example.Show.S01E01.720p.HDTV.x264-SCENE", "basename_no_ext": "example.show.s01e01", "tag": "-SCENE"},
            "Example.Show.S01E01.720p.HDTV.x264-SCENE",
        ),
        (
            {"basename_no_ext": "schindlers list", "name": "Schindler's List 1993 1080p BluRay DD+ 5.1 x264-GRP", "tag": "-GRP"},
            "Schindlers.List.1993.1080p.BluRay.DDP5.1.x264-GRP",
        ),
        (
            {"basename_no_ext": "some folder", "name": "Mission Impossible - Dead Reckoning 2023 1080p BluRay DTS-HD MA 5.1 AVC REMUX-FraMeSToR", "tag": "-FraMeSToR"},
            "Mission.Impossible.Dead.Reckoning.2023.1080p.BluRay.DTS-HD.MA.5.1.AVC.REMUX-FraMeSToR",
        ),
        (
            {
                "basename_no_ext": "You.Me.and.the.Christmas.Trees.2021.720p.WEB.H264-AFO",
                "name": "You Me and the Christmas Trees 2021 720p WEB DDP5.1 H264-AFO",
                "tag": "-AFO",
            },
            "You.Me.and.the.Christmas.Trees.2021.720p.WEB.DDP5.1.H264-AFO",
        ),
    ],
)
def test_name_keeps_the_release_name_with_dots(fields, expected):
    assert name(video(**fields)) == expected


def test_a_single_episode_in_a_season_folder_is_named_after_the_episode_file():
    meta = video(
        category="TV",
        basename_no_ext="Day.Pass.S02.2160p.NBLA.WEB-DL.AAC2.0.H.265-GROUP",
        isdir=True,
        season="S02",
        episode="E01",
        filelist=["/data/Day.Pass.S02.2160p.NBLA.WEB-DL.AAC2.0.H.265-GROUP/Day.Pass.S02E01.Not.Just.Beef.2160p.NBLA.WEB-DL.AAC2.0.H.265-GROUP.mkv"],
        tag="-GROUP",
    )

    assert name(meta) == "Day.Pass.S02E01.Not.Just.Beef.2160p.NBLA.WEB-DL.AAC2.0.H.265-GROUP"


def test_romanian_dub_is_marked_right_before_the_group():
    meta = video(basename_no_ext="Gladiator.II.2024.2160p.AMZN.WEB-DL.DDP5.1.H.265-FLUX", tag="-FLUX", audio_languages=["English", "Romanian"])

    assert name(meta) == "Gladiator.II.2024.2160p.AMZN.WEB-DL.DDP5.1.H.265.RoDubbed-FLUX"


@pytest.mark.parametrize(
    "fields",
    [
        {"subtitle_languages": ["Romanian"]},
        {"audio_languages": ["Romanian"], "origin_country": ["RO"]},
        {"audio_languages": ["Romanian"], "original_language": "ro"},
        {"audio_languages": ["Romanian"], "basename_no_ext": "Film.2024.1080p.WEB-DL.DDP5.1.H.264.RoDubbed-GRP"},
    ],
)
def test_no_rodubbed_for_subtitles_romanian_productions_or_names_that_have_it(fields):
    values = {"basename_no_ext": "Film.2024.1080p.WEB-DL.DDP5.1.H.264-GRP", "tag": "-GRP", **fields}

    assert name(video(**values)) == values["basename_no_ext"]


def test_a_manual_name_is_sent_as_typed():
    assert name(video(manual_name=" My Name ", audio_languages=["Romanian"], tag="-GRP")) == "My Name"


def screenshot(number: int) -> dict[str, str]:
    return {"raw_url": f"https://img.example/{number}.png", "web_url": f"https://img.example/page/{number}", "img_url": f"https://img.example/t/{number}.png"}


def test_description_follows_the_site_layout():
    meta = video(
        name="Gladiator II 2024 1080p WEB-DL DDP5.1 H.264-GRP",
        tag="-GRP",
        youtube="https://www.youtube.com/watch?v=4rgYUipGJNo",
        image_list=[screenshot(n) for n in range(1, 9)],
    )

    description = asyncio.run(tracker().get_description(meta))["description"]

    def shot(n: int) -> str:
        return f"[url=https://img.example/{n}.png][img=350]https://img.example/{n}.png[/img][/url]"

    assert description == (
        "[center][size=6][b]GLADIATOR.II.2024.1080P.WEB-DL.DDP5.1.H.264-GRP[/b][/size][/center]\n\n"
        "[center][youtube]4rgYUipGJNo[/youtube][/center]\n\n"
        f"[center]\n{shot(1)} {shot(2)} {shot(3)}\n{shot(4)} {shot(5)} {shot(6)}\n[/center]"
    )


def test_description_is_the_usual_one_when_the_standard_is_switched_off(monkeypatch: pytest.MonkeyPatch):
    async def usual(_self: UNIT3D, _meta: Meta) -> dict[str, str]:
        return {"description": "usual description"}

    monkeypatch.setattr(UNIT3D, "get_description", usual)
    meta = video(title="Gladiator II", year=2024, image_list=[screenshot(n) for n in range(1, 9)])

    assert asyncio.run(tracker(standard_description=False).get_description(meta)) == {"description": "usual description"}
    assert asyncio.run(tracker().get_description(meta))["description"] != "usual description"


def test_description_without_trailer_or_screenshots_is_the_release_name():
    meta = video(name="Film 2024 1080p WEB-DL H.264-GRP", tag="-GRP")

    assert asyncio.run(tracker().get_description(meta))["description"] == "[center][size=6][b]FILM.2024.1080P.WEB-DL.H.264-GRP[/b][/size][/center]"


def test_upload_sends_the_sites_fields_and_the_screenshot_links(monkeypatch):
    async def stock_data(_self, _meta, **_options):
        return {
            "name": "Film.2020.1080p.BluRay.x264-GRP",
            "category_id": "1",
            "type_id": "12",
            "resolution_id": "3",
            "anonymous": "0",
            "mod_queue_opt_in": "1",
            "featured": "0",
            "free": "0",
            "doubleup": "0",
            "sticky": "0",
            "internal": "0",
            "stream": "0",
            "sd": "0",
        }

    monkeypatch.setattr(UNIT3D, "get_data", stock_data)
    meta = video(image_list=[screenshot(n) for n in range(1, 8)])

    data = asyncio.run(tracker().get_data(meta))
    preview = asyncio.run(tracker().get_data(meta, preview=True))

    assert data == {
        "name": "Film.2020.1080p.BluRay.x264-GRP",
        "category_id": "1",
        "type_id": "12",
        "resolution_id": "3",
        "anonymous": "0",
        "mod_queue_opt_in": "1",
        "screenshots[]": [f"https://img.example/{n}.png" for n in range(1, 7)],
    }
    assert "screenshots[]" not in preview


@pytest.mark.parametrize(("configured", "expected"), [(True, "1"), (False, "0")])
def test_moderation_queue_follows_the_config(configured, expected):
    assert asyncio.run(tracker(modq=configured).get_additional_data(video())) == {"mod_queue_opt_in": expected}


def checked(**fields: Any) -> Meta:
    values = {"basename_no_ext": "Film.2024.1080p.WEB-DL.DDP5.1.H.264-GRP", "tag": "-GRP", "screens": 6, "filelist": ["/data/Film.mkv"], **fields}
    return video(**values)


@pytest.mark.parametrize(
    "fields",
    [
        {"basename_no_ext": "Film.2024.HDCAM.x264-GRP"},
        {"basename_no_ext": "Film.2024.1080p.TELESYNC.x264-GRP"},
        {"basename_no_ext": "Film.2024.2160p.UPSCALED.WEB-DL.x265-GRP"},
        {"basename_no_ext": "Film.2024.1080p.HC.WEB-DL.x264-GRP"},
        {"basename_no_ext": "Film.2024.1080p.HARDSUB.WEB-DL.x264-GRP"},
        {"basename_no_ext": "Film.2024.1080p.WEB-DL.HARDCODEDSUB.x264-GRP"},
        {"filelist": ["/data/Film/film.part1.rar", "/data/Film/film.r00"]},
        {"screens": 4},
    ],
)
def test_checks_stop_what_the_site_rejects_or_holds_back(fields):
    assert asyncio.run(tracker().get_additional_checks(checked(**fields))) is False


def test_checks_pass_a_clean_release():
    assert asyncio.run(tracker().get_additional_checks(checked())) is True


def video_track(**fields: Any) -> dict[str, Any]:
    return {"media": {"track": [{"@type": "Video", **fields}]}}


@pytest.mark.parametrize(
    ("resolution", "encode", "format", "track"),
    [
        ("720p", " x264", "AVC", {"Format": "AVC", "BitRate": "1150000"}),
        ("720p", " x264", "AVC", {"Format": "AVC", "BitRate": "1499000"}),
        ("1080p", " x264", "AVC", {"Format": "AVC", "BitRate": "2534006"}),
        ("1080p", " x264", "AVC", {"Format": "AVC", "BitRate": {}, "BitRate_Nominal": "2250000"}),
        ("1080p", " x264", "AVC", {"Format": "AVC", "BitRate": "2999000"}),
        ("1080p", " x265", "HEVC", {"Format": "HEVC", "BitRate": "2020000"}),
        ("1080p", " AV1", "AV1", {"Format": "AV1", "BitRate": "1000000"}),
        ("2160p", " x265", "HEVC", {"Format": "HEVC", "BitRate": "7900000"}),
        ("2160p", " x264", "AVC", {"Format": "AVC", "BitRate": "1000000"}),
    ],
)
def test_low_bitrate_uploads_are_skipped_before_upload(resolution, encode, format, track):
    meta = checked(resolution=resolution, video_encode=encode, video_codec=format, mediainfo=video_track(**track))

    assert tracker().low_bitrate_message(meta) is not None
    assert asyncio.run(tracker().get_additional_checks(meta)) is False


def test_low_bitrate_skip_message_names_the_bitrate_and_minimum(caplog):
    meta = checked(resolution="1080p", video_encode=" x264", video_codec="AVC", mediainfo=video_track(Format="AVC", BitRate="2534006"))

    with caplog.at_level("INFO"):
        assert asyncio.run(tracker().get_additional_checks(meta)) is False
    assert "the video bitrate is 2.53 Mbps; SeedCore requires at least 3 Mbps for 1080p video" in caplog.text


@pytest.mark.parametrize(
    ("resolution", "encode", "format", "track"),
    [
        ("720p", " x264", "AVC", {"Format": "AVC", "BitRate": "1500000"}),
        ("1080p", " x264", "AVC", {"Format": "AVC", "BitRate": "3000000"}),
        ("1080p", " x265", "HEVC", {"Format": "HEVC", "BitRate": "3000000"}),
        ("1080p", " AV1", "AV1", {"Format": "AV1", "BitRate": "3000000"}),
        ("1080p", " x264", "AVC", {"Format": "AVC", "BitRate": {}}),
        ("2160p", " x265", "HEVC", {"Format": "HEVC", "BitRate": "8000000"}),
        ("2160p", " AV1", "AV1", {"Format": "AV1", "BitRate": "8000000"}),
        ("2160p", " x265", "HEVC", {"Format": "HEVC", "BitRate": {}}),
        ("4320p", " x265", "HEVC", {"Format": "HEVC", "BitRate": "1000000"}),
    ],
)
def test_low_bitrate_check_passes_other_uploads(resolution, encode, format, track):
    meta = checked(resolution=resolution, video_encode=encode, video_codec=format, mediainfo=video_track(**track))

    assert asyncio.run(tracker().get_additional_checks(meta)) is True


def test_a_release_without_a_group_gets_nogroup():
    meta = checked(tag="", basename_no_ext="Film.2024.1080p.WEB-DL.DDP5.1.H.264")

    assert name(meta) == "Film.2024.1080p.WEB-DL.DDP5.1.H.264-nogroup"
    assert asyncio.run(tracker().get_additional_checks(meta)) is True


def test_search_drops_the_type_filter_because_ro_types_share_a_slot():
    params = [("tmdbId", "1"), ("resolutions[]", "3"), ("types[]", "12")]

    urls = asyncio.run(tracker().get_search_urls(video(), params))

    assert urls == [("https://seedcore.net/api/torrents/filter", [("tmdbId", "1"), ("resolutions[]", "3")], False)]


class FakeResponse:
    def __init__(self, status_code: int, payload: Any) -> None:
        self.status_code = status_code
        self.payload = payload

    def raise_for_status(self) -> None:
        pass

    def json(self) -> Any:
        if isinstance(self.payload, Exception):
            raise self.payload
        return self.payload


class FakeAsyncClient:
    def __init__(self, calls: list[tuple[str, Any]], slot: FakeResponse) -> None:
        self.calls = calls
        self.slot = slot

    async def __aenter__(self) -> FakeAsyncClient:
        return self

    async def __aexit__(self, *_args: Any) -> None:
        pass

    async def get(self, url: str, *, headers: dict[str, str], params: Any) -> FakeResponse:
        assert headers["authorization"] == "Bearer test-key"
        self.calls.append((url, params))
        if url.endswith("/check-slot"):
            return self.slot
        return FakeResponse(200, {"data": []})


def search(monkeypatch: pytest.MonkeyPatch, slot: FakeResponse, meta: Meta) -> list[tuple[str, Any]]:
    calls: list[tuple[str, Any]] = []
    monkeypatch.setattr("src.trackers.UNIT3D.httpx.AsyncClient", lambda **_kwargs: FakeAsyncClient(calls, slot))
    asyncio.run(tracker().search_existing(meta))
    return calls


def test_a_taken_slot_blocks_with_the_sites_message(monkeypatch):
    meta = video(category="TV", tmdb=1399, season="S01", episode="E04", season_int=1, episode_int=4, basename_no_ext="Show.S01E04.1080p.WEB-DL.DDP5.1.H.264-GRP", tag="-GRP")

    calls = search(monkeypatch, FakeResponse(200, {"available": False, "message": "HDR WEB-DL slot taken by torrent 42"}), meta)

    slot_url, params = calls[-1]
    assert slot_url == "https://seedcore.net/api/torrents/check-slot"
    assert params == {
        "name": "Show.S01E04.1080p.WEB-DL.DDP5.1.H.264-GRP",
        "category_id": "2",
        "type_id": "25",
        "resolution_id": "3",
        "tmdb": "1399",
        "season_number": "1",
        "episode_number": "4",
    }
    decision = meta[SLOT_DECISION_KEY]
    assert decision.verdict is Verdict.BLOCK
    assert decision.reason == "HDR WEB-DL slot taken by torrent 42"
    assert asyncio.run(evaluate_slots([], meta, "SEEDCORE", {"DEFAULT": {}})) is decision


@pytest.mark.parametrize("payload", [{"available": True}, {"success": True, "data": {"available": True, "message": ""}}])
def test_a_free_slot_allows_the_upload(monkeypatch, payload):
    meta = video(tmdb=558449)

    search(monkeypatch, FakeResponse(200, payload), meta)

    assert meta[SLOT_DECISION_KEY].verdict is Verdict.ALLOW


@pytest.mark.parametrize("slot", [FakeResponse(404, {"message": "Not found"}), FakeResponse(200, {"message": "?"}), FakeResponse(200, ValueError("not json"))])
def test_no_answer_uses_the_local_slot_check(monkeypatch, slot):
    meta = slot_meta(tmdb=558449)

    calls = search(monkeypatch, slot, meta)

    assert any(url.endswith("/check-slot") for url, _params in calls)
    assert SLOT_DECISION_KEY not in meta
    decision = asyncio.run(evaluate_slots([], meta, "SEEDCORE", {"DEFAULT": {}}))
    assert decision is not None
    assert decision.verdict is Verdict.ALLOW


def slot_meta(**fields: Any) -> Meta:
    values: dict[str, Any] = {
        "category": "MOVIE",
        "name": "Film.2024.1080p.WEB-DL.DDP5.1.H.264-GRP",
        "type": "WEBDL",
        "resolution": "1080p",
        "video_encode": "H.264",
        "hdr": "",
        "basename_no_ext": "Film.2024.1080p.WEB-DL.DDP5.1.H.264-GRP",
        "tag": "-GRP",
    }
    values.update(fields)
    return Meta(**values)


@pytest.mark.parametrize(
    ("upload", "existing", "verdict"),
    [
        ({}, "Other.Film.2024.1080p.AMZN.WEB-DL.DDP5.1.H.264-OTHER", Verdict.BLOCK),
        ({}, "Other.Film.2024.1080p.AMZN.WEB-DL.DDP5.1.H.265-OTHER", Verdict.BLOCK),
        ({}, "Other.Film.2024.720p.AMZN.WEB-DL.DDP5.1.H.265-OTHER", Verdict.BLOCK),
        ({}, "Other.Film.2024.2160p.AMZN.WEB-DL.DDP5.1.H.265-OTHER", Verdict.BLOCK),
        ({"video_encode": "H.265", "name": "Film.2024.1080p.WEB-DL.DDP5.1.H.265-GRP"}, "Other.Film.2024.1080p.WEB-DL.DDP5.1.H.265-OTHER", Verdict.BLOCK),
        ({"video_encode": "AV1", "name": "Film.2024.1080p.WEB-DL.DDP5.1.AV1-GRP"}, "Other.Film.2024.1080p.WEB-DL.DDP5.1.AV1-OTHER", Verdict.BLOCK),
        ({"video_encode": "H.265", "hdr": "HDR10", "name": "Film.2024.1080p.HDR.WEB-DL.DDP5.1.H.265-GRP"}, "Other.Film.2024.1080p.WEB-DL.DDP5.1.H.265-OTHER", Verdict.ALLOW),
        ({"video_encode": "H.265", "hdr": "HDR10", "name": "Film.2024.1080p.HDR.WEB-DL.DDP5.1.H.265-GRP"}, "Other.Film.2024.1080p.HDR.WEB-DL.DDP5.1.H.265-OTHER", Verdict.BLOCK),
        ({"video_encode": "H.265", "hdr": "DV", "name": "Film.2024.1080p.DV.WEB-DL.DDP5.1.H.265-GRP"}, "Other.Film.2024.1080p.HDR.WEB-DL.DDP5.1.H.265-OTHER", Verdict.ALLOW),
        ({"video_encode": "H.265", "hdr": "DV", "name": "Film.2024.1080p.DV.WEB-DL.DDP5.1.H.265-GRP"}, "Other.Film.2024.1080p.DV.WEB-DL.DDP5.1.H.265-OTHER", Verdict.BLOCK),
        ({"edition": "Extended", "name": "Film.2024.Extended.1080p.WEB-DL.DDP5.1.H.264-GRP"}, "Other.Film.2024.1080p.WEB-DL.DDP5.1.H.264-OTHER", Verdict.BLOCK),
        ({"type": "REMUX", "name": "Film.2024.1080p.BluRay.REMUX.AVC-GRP"}, "Other.Film.2024.1080p.WEB-DL.DDP5.1.H.264-OTHER", Verdict.ALLOW),
        ({"type": "ENCODE", "name": "Film.2024.1080p.BluRay.x264-GRP", "video_encode": "x264"}, "Other.Film.2024.1080p.WEB-DL.DDP5.1.H.264-OTHER", Verdict.ALLOW),
        ({"type": "ENCODE", "name": "Film.2024.1080p.BluRay.x264-GRP", "video_encode": "x264"}, "Other.Film.2024.1080p.BluRay.x264-OTHER", Verdict.BLOCK),
        ({"type": "WEBRIP", "name": "Film.2024.1080p.WEBRip.x264-GRP", "video_encode": "x264"}, "Other.Film.2024.1080p.WEB-DL.DDP5.1.H.265-OTHER", Verdict.BLOCK),
        ({"category": "TV", "tv_pack": True, "season": "S01", "name": "Show.S01.1080p.WEB-DL.DDP5.1.H.264-GRP"}, "Other.Show.S01E04.1080p.WEB-DL.DDP5.1.H.264-OTHER", Verdict.ALLOW),
        ({"category": "TV", "tv_pack": True, "season": "S01", "name": "Show.S01.1080p.WEB-DL.DDP5.1.H.264-GRP"}, "Other.Show.S01.2160p.WEB-DL.DDP5.1.H.264-OTHER", Verdict.BLOCK),
        ({"category": "TV", "season": "S01", "episode": "E04", "episode_int": 4, "name": "Show.S01E04.1080p.WEB-DL.DDP5.1.H.264-GRP"}, "Other.Show.S01E04.1080p.WEB-DL.DDP5.1.H.264-OTHER", Verdict.BLOCK),
        ({"category": "TV", "season": "S01", "episode": "E04", "episode_int": 4, "name": "Show.S01E04.1080p.WEB-DL.DDP5.1.H.264-GRP"}, "Other.Show.S01E05.1080p.WEB-DL.DDP5.1.H.264-OTHER", Verdict.ALLOW),
    ],
)
def test_seedcore_release_slot_dupes(upload, existing, verdict):
    decision = asyncio.run(evaluate_slots([{"name": existing}], slot_meta(**upload), "SEEDCORE", {"DEFAULT": {}}))

    assert decision is not None
    assert decision.verdict is verdict
    if verdict is Verdict.BLOCK:
        assert decision.conflicts == [{"name": existing}]


def test_seedcore_local_slot_block_wins_over_a_free_site_answer():
    meta = slot_meta()
    meta[SLOT_DECISION_KEY] = site_decision(True)

    decision = asyncio.run(evaluate_slots([{"name": "Other.Film.2024.1080p.WEB-DL.DDP5.1.H.264-OTHER"}], meta, "SEEDCORE", {"DEFAULT": {}}))

    assert decision is not None
    assert decision.verdict is Verdict.BLOCK


def test_seedcore_site_slot_block_is_kept_when_local_slot_is_free():
    meta = slot_meta()
    meta[SLOT_DECISION_KEY] = site_decision(False, "Slot taken by an existing release")

    decision = asyncio.run(evaluate_slots([], meta, "SEEDCORE", {"DEFAULT": {}}))

    assert decision is meta[SLOT_DECISION_KEY]
    assert decision.verdict is Verdict.BLOCK
    status = meta.tracker_status["SEEDCORE"]
    assert status["no_bypass"] is True
    assert "Slot taken by an existing release" in status["status_message"]


def test_seedcore_same_slot_block_is_a_hard_block_without_a_prompt(monkeypatch):
    from src.uphelper import UploadHelper

    meta = slot_meta()
    meta["dupe"] = False
    meta["unattended"] = False
    decision = asyncio.run(evaluate_slots([{"name": "Other.Film.2024.1080p.WEB-DL.DDP5.1.H.264-OTHER"}], meta, "SEEDCORE", {"DEFAULT": {}}))

    assert decision is not None
    assert decision.verdict is Verdict.BLOCK
    status = meta.tracker_status["SEEDCORE"]
    assert status["no_bypass"] is True
    assert "SDR · WEB-DL" in status["status_message"]

    async def no_prompt(*_args: Any, **_kwargs: Any) -> bool:
        raise AssertionError("duplicate prompt must not appear for a SeedCore same-slot block")

    monkeypatch.setattr("src.uphelper.cli_ui.ask_yes_no", no_prompt)
    helper = UploadHelper({"DEFAULT": {}})
    is_dupe, _meta = asyncio.run(helper._dupe_check([], meta, "SEEDCORE", decision))
    assert is_dupe is True


def test_discs_are_left_to_the_basic_dupe_check(monkeypatch):
    meta = video(is_disc="BDMV", type="DISC", tmdb=558449)

    calls = search(monkeypatch, FakeResponse(200, {"available": False}), meta)

    assert all(not url.endswith("/check-slot") for url, _params in calls)
    assert SLOT_DECISION_KEY not in meta


def upload_with(monkeypatch: pytest.MonkeyPatch, wrap: Any) -> tuple[bool, list[Meta], Meta]:
    uploaded: list[Meta] = []

    async def base_upload(_self: Any, meta: Meta) -> bool:
        uploaded.append(meta)
        return True

    async def base_path(_meta: Meta, _tracker: str, _config: Any) -> Path:
        return Path("base.torrent")

    monkeypatch.setattr(UNIT3D, "upload", base_upload)
    monkeypatch.setattr("src.trackers.UNIT3D.seedcore.select_folder_variant", wrap)
    seedcore = tracker()
    monkeypatch.setattr(seedcore.common, "get_base_torrent_path", base_path)
    meta = video(image_list=[screenshot(n) for n in range(1, 7)])
    return asyncio.run(seedcore.upload(meta)), uploaded, meta


def test_upload_stops_with_fewer_than_six_screenshots(monkeypatch):
    async def base_upload(_self: Any, _meta: Meta) -> bool:
        raise AssertionError("uploaded")

    monkeypatch.setattr(UNIT3D, "upload", base_upload)
    meta = video(image_list=[screenshot(n) for n in range(1, 5)])

    assert asyncio.run(tracker().upload(meta)) is False
    assert meta.tracker_status["SEEDCORE"]["status_message"] == "data error: SeedCore needs 6 screenshots, only 4 were uploaded"


def test_claims_match_seedcores_own_type_ids(tmp_path, monkeypatch):
    setup = TrackerSetup(config={})
    monkeypatch.setattr(setup, "_create_tracker_instance", lambda _name: tracker())
    claims = tmp_path / "data" / "banned" / "SEEDCORE_claimed_releases.json"
    claims.parent.mkdir(parents=True)
    claims.write_text(json.dumps({"extracted_data": [{"title": "Film", "season": None, "tmdb_id": 123, "resolutions": ["3"], "types": ["12"]}]}))
    meta = video(base_dir=str(tmp_path), tmdb=123)

    assert asyncio.run(setup.check_tracker_claims(meta, "SEEDCORE"))


def test_upload_shows_the_sites_validation_details(monkeypatch, tmp_path):
    torrent = tmp_path / "test.torrent"
    torrent.write_bytes(b"d4:infod4:name1:aee")

    async def payload(_meta: Meta) -> tuple[dict[str, str], list[Any]]:
        return {"name": "Film.2024.1080p.BluRay.AAC5.1.x264-nogroup"}, []

    async def base_path(_meta: Meta, _tracker: str, _config: Any) -> Path:
        return torrent

    class Response:
        status_code = 200
        headers: dict[str, str] = {}

        def raise_for_status(self) -> None:
            pass

        def json(self) -> dict[str, Any]:
            return {
                "success": False,
                "message": "Validation Error.",
                "data": {
                    "torrent": ["Rejected: the video bitrate (2.53 Mbps) is below the minimum of 3 Mbps for 1080p video encoded with AVC or older codecs."],
                },
            }

    class Client:
        async def __aenter__(self) -> Client:
            return self

        async def __aexit__(self, *_args: Any) -> None:
            pass

        async def post(self, **_kwargs: Any) -> Response:
            return Response()

    seedcore = UNIT3D({"DEFAULT": {}, "TRACKERS": {"SEEDCORE": {"api_key": "test-key"}}}, "SEEDCORE")
    monkeypatch.setattr(seedcore, "get_upload_payload", payload)
    monkeypatch.setattr(seedcore, "observe_api_key_expiry", lambda *_args, **_kwargs: None)
    monkeypatch.setattr(seedcore.common, "get_base_torrent_path", base_path)
    monkeypatch.setattr("src.trackers.UNIT3D.httpx.AsyncClient", lambda **_kwargs: Client())
    meta = video(tracker_status={"SEEDCORE": {}})
    meta.debug = False

    assert asyncio.run(seedcore.upload(meta)) is False
    message = meta.tracker_status["SEEDCORE"]["status_message"]
    assert message == (
        "API error: Validation Error. - torrent: Rejected: the video bitrate (2.53 Mbps) "
        "is below the minimum of 3 Mbps for 1080p video encoded with AVC or older codecs."
    )


def test_upload_wraps_the_torrent_in_a_folder_first(monkeypatch):
    calls: list[tuple[str, Path]] = []

    def wrap(_meta: Meta, tracker_name: str, current: Path) -> Path:
        calls.append((tracker_name, current))
        return Path("folder.torrent")

    result, uploaded, _meta = upload_with(monkeypatch, wrap)

    assert result is True
    assert calls == [("SEEDCORE", Path("base.torrent"))]
    assert len(uploaded) == 1


@pytest.mark.parametrize("failure", [None, OSError("unreadable torrent")])
def test_upload_stops_without_a_folder_torrent(monkeypatch, failure):
    def wrap(_meta: Meta, _tracker: str, _current: Path) -> Path | None:
        if isinstance(failure, Exception):
            raise failure
        return failure

    result, uploaded, meta = upload_with(monkeypatch, wrap)

    assert result is False
    assert uploaded == []
    assert "top-level folder" in meta.tracker_status["SEEDCORE"]["status_message"]
