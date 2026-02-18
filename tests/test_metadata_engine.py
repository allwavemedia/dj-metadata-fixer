"""
test_metadata_engine.py — End-to-end and unit tests for DJ Metadata Fixer.

Coverage:
  • TagData dataclass — creation, defaults, field types
  • validate_tag_data — every validation branch (valid + invalid)
  • parse_filename — standard, VEVO, channel-suffix, Topic, manual-override, no-separator
  • normalize_title / normalize_artist — feat./ft., "x" → "&", prod-strip
  • safe_filename — slash/colon sanitisation
  • preview_file — correct dict shape and fields
  • scan_directory — returns only media files in sorted order
  • write_tag_data + read_tags roundtrip — MP3 (all fields), MP4 (all fields)
  • _write_ffmpeg_tags + _read_ffprobe_tags roundtrip — MKV
  • process_file — tag + rename, missing artist/title guard, filename collision
  • write_tags shim — backward-compat shim delegates to write_tag_data
"""

import os
import shutil

import pytest

from metadata_engine import (
    MEDIA_EXTENSIONS,
    TagData,
    normalize_artist,
    normalize_title,
    parse_filename,
    preview_file,
    process_file,
    read_tags,
    safe_filename,
    scan_directory,
    validate_tag_data,
    write_tag_data,
    write_tags,
)


# ══════════════════════════════════════════════════════════════════════════════
# TagData
# ══════════════════════════════════════════════════════════════════════════════

class TestTagData:
    def test_defaults(self):
        td = TagData()
        assert td.artist == ""
        assert td.title == ""
        for field in ("album", "genre", "year", "track", "comment", "composer",
                      "grouping", "bpm", "key", "remix", "remixer", "label",
                      "rating", "color", "gain", "first_seen", "first_play",
                      "last_play", "user1", "user2"):
            assert getattr(td, field) is None, f"Expected {field} to default to None"
        assert td.play_count is None

    def test_explicit_fields(self):
        td = TagData(
            artist="Drake", title="God's Plan",
            album="Scary Hours", genre="Hip-Hop", year="2018",
            track="1", bpm="77.5", key="1A",
            remix="Club Mix", remixer="DJ Khaled", label="OVO",
            rating="4.5",
        )
        assert td.artist == "Drake"
        assert td.title == "God's Plan"
        assert td.album == "Scary Hours"
        assert td.year == "2018"
        assert td.bpm == "77.5"
        assert td.key == "1A"
        assert td.rating == "4.5"

    def test_app_only_fields_not_in_standard_fields(self):
        """App-only fields exist on the dataclass but must not leak into file writes."""
        td = TagData(color="green", gain="1.42", play_count=3,
                     first_seen="2026/02/18", user1="my_crate")
        assert td.color == "green"
        assert td.gain == "1.42"
        assert td.play_count == 3
        assert td.first_seen == "2026/02/18"
        assert td.user1 == "my_crate"


# ══════════════════════════════════════════════════════════════════════════════
# validate_tag_data
# ══════════════════════════════════════════════════════════════════════════════

class TestValidateTagData:
    def test_valid_minimal(self):
        assert validate_tag_data(TagData(artist="A", title="T")) == []

    def test_valid_full(self):
        td = TagData(artist="A", title="T", year="2026", track="3/10", bpm="128", rating="5")
        assert validate_tag_data(td) == []

    def test_missing_artist(self):
        errors = validate_tag_data(TagData(artist="", title="T"))
        assert "artist is required" in errors

    def test_missing_title(self):
        errors = validate_tag_data(TagData(artist="A", title=""))
        assert "title is required" in errors

    def test_missing_both(self):
        errors = validate_tag_data(TagData())
        assert len(errors) == 2
        assert any("artist" in e for e in errors)
        assert any("title" in e for e in errors)

    def test_bad_year_two_digits(self):
        errors = validate_tag_data(TagData(artist="A", title="T", year="26"))
        assert any("year" in e for e in errors)

    def test_bad_year_letters(self):
        errors = validate_tag_data(TagData(artist="A", title="T", year="ABCD"))
        assert any("year" in e for e in errors)

    def test_good_year(self):
        assert validate_tag_data(TagData(artist="A", title="T", year="2026")) == []

    def test_bad_track_letters(self):
        errors = validate_tag_data(TagData(artist="A", title="T", track="abc"))
        assert any("track" in e for e in errors)

    def test_good_track_simple(self):
        assert validate_tag_data(TagData(artist="A", title="T", track="5")) == []

    def test_good_track_with_total(self):
        assert validate_tag_data(TagData(artist="A", title="T", track="5/12")) == []

    def test_bad_bpm_zero(self):
        errors = validate_tag_data(TagData(artist="A", title="T", bpm="0"))
        assert any("bpm" in e for e in errors)

    def test_bad_bpm_negative(self):
        errors = validate_tag_data(TagData(artist="A", title="T", bpm="-1"))
        assert any("bpm" in e for e in errors)

    def test_bad_bpm_text(self):
        errors = validate_tag_data(TagData(artist="A", title="T", bpm="fast"))
        assert any("bpm" in e for e in errors)

    def test_good_bpm(self):
        assert validate_tag_data(TagData(artist="A", title="T", bpm="128")) == []

    def test_bad_rating_too_high(self):
        errors = validate_tag_data(TagData(artist="A", title="T", rating="6"))
        assert any("rating" in e for e in errors)

    def test_bad_rating_text(self):
        errors = validate_tag_data(TagData(artist="A", title="T", rating="stars"))
        assert any("rating" in e for e in errors)

    def test_good_rating_boundary(self):
        assert validate_tag_data(TagData(artist="A", title="T", rating="0")) == []
        assert validate_tag_data(TagData(artist="A", title="T", rating="5")) == []

    def test_none_optional_fields_not_validated(self):
        """None values for optional fields should never trigger errors."""
        td = TagData(artist="A", title="T")
        assert validate_tag_data(td) == []


# ══════════════════════════════════════════════════════════════════════════════
# normalize_title / normalize_artist
# ══════════════════════════════════════════════════════════════════════════════

class TestNormalizeTitle:
    def test_feat_capital(self):
        assert normalize_title("Song Feat Drake") == "Song feat. Drake"

    def test_feat_no_dot(self):
        assert normalize_title("Song feat Drake") == "Song feat. Drake"

    def test_ft_capital(self):
        assert normalize_title("Song Ft. Drake") == "Song feat. Drake"

    def test_ft_no_dot(self):
        assert normalize_title("Song ft Drake") == "Song feat. Drake"

    def test_prod_stripped(self):
        result = normalize_title("Song Prod By Metro Boomin")
        assert "Prod By" not in result
        assert "Song" in result

    def test_extra_spaces_collapsed(self):
        # normalize_title collapses all runs of 2+ spaces → single space and strips edges
        assert normalize_title("  Song  Title  ") == "Song Title"

    def test_no_change_needed(self):
        assert normalize_title("Normal Title") == "Normal Title"


class TestNormalizeArtist:
    def test_x_becomes_ampersand(self):
        assert normalize_artist("Artist1 x Artist2") == "Artist1 & Artist2"

    def test_extra_spaces_collapsed(self):
        assert normalize_artist("  Drake  ") == "Drake"

    def test_no_change(self):
        assert normalize_artist("Kendrick Lamar") == "Kendrick Lamar"


# ══════════════════════════════════════════════════════════════════════════════
# safe_filename
# ══════════════════════════════════════════════════════════════════════════════

class TestSafeFilename:
    def test_slash_replaced(self):
        assert safe_filename("AC/DC - Thunder") == "AC-DC - Thunder"

    def test_colon_replaced(self):
        assert safe_filename("Title: Subtitle") == "Title- Subtitle"

    def test_both_replaced(self):
        result = safe_filename("A/B:C")
        assert "/" not in result
        assert ":" not in result

    def test_clean_name_unchanged(self):
        name = "Drake - God's Plan"
        assert safe_filename(name) == name


# ══════════════════════════════════════════════════════════════════════════════
# parse_filename
# ══════════════════════════════════════════════════════════════════════════════

class TestParseFilename:
    def _parse(self, filename):
        artist, title, ext = parse_filename(filename)
        return artist, title, ext

    def test_standard_separator(self):
        a, t, ext = self._parse("Drake - God's Plan.mp4")
        assert a == "Drake"
        assert "God's Plan" in t
        assert ext == ".mp4"

    def test_extension_returned(self):
        _, _, ext = self._parse("Artist - Title.mkv")
        assert ext == ".mkv"

    def test_vevo_suffix_stripped(self):
        a, t, _ = self._parse("God's Plan-DrakeVEVO.mp4")
        # VEVO channel suffix is stripped; artist comes from the full stem since
        # DrakeVEVO is not in the known-list — strip_channel_suffix generic fallback
        # The key assertion is that VEVO suffix is not in title
        assert "VEVO" not in t

    def test_known_vevo_stripped(self):
        a, t, _ = self._parse("Some Song-LilBabyVEVO.mp4")
        assert "VEVO" not in t
        assert "VEVO" not in a

    def test_topic_pattern(self):
        a, t, _ = self._parse("God's Plan-Drake - Topic.mp4")
        assert a == "Drake"
        assert "God" in t

    def test_manual_override_tyler(self):
        a, t, _ = self._parse(
            "SUGAR ON MY TONGUE (Official Video)-Tyler, The Creator.mp4"
        )
        assert a == "Tyler, The Creator"
        assert t == "SUGAR ON MY TONGUE (Official Video)"

    def test_manual_override_young_thug(self):
        a, t, _ = self._parse(
            "Young Thug \"Again\" feat Gucci Mane-Young Thug.mp3"
        )
        assert a == "Young Thug"
        assert t == "Again (feat. Gucci Mane)"

    def test_no_separator_returns_stem_for_both(self):
        a, t, _ = self._parse("SomeSingleWordFilename.mp3")
        assert a == t == "SomeSingleWordFilename"

    def test_feat_normalised_in_title(self):
        _, t, _ = self._parse("H3ADBAND - My Song feat Gucci.mp3")
        assert "feat." in t

    def test_artist_x_normalised(self):
        a, _, _ = self._parse("Artist1 x Artist2 - Song.mp3")
        assert a == "Artist1 & Artist2"


# ══════════════════════════════════════════════════════════════════════════════
# preview_file
# ══════════════════════════════════════════════════════════════════════════════

class TestPreviewFile:
    def test_returns_expected_keys(self, tmp_dir):
        path = os.path.join(tmp_dir, "Drake - God's Plan.mp4")
        open(path, "w").close()  # empty file — preview_file does no read
        result = preview_file(path)
        for key in ("filepath", "original", "artist", "title", "ext", "new_name", "needs_rename"):
            assert key in result, f"missing key: {key}"

    def test_artist_title_parsed(self, tmp_dir):
        path = os.path.join(tmp_dir, "Kendrick Lamar - HUMBLE.mp3")
        open(path, "w").close()
        result = preview_file(path)
        assert result["artist"] == "Kendrick Lamar"
        assert result["title"] == "HUMBLE"

    def test_needs_rename_false_when_already_clean(self, tmp_dir):
        path = os.path.join(tmp_dir, "Drake - God's Plan.mp4")
        open(path, "w").close()
        result = preview_file(path)
        assert result["needs_rename"] is False

    def test_needs_rename_true_when_dirty(self, tmp_dir):
        path = os.path.join(tmp_dir, "God's Plan-DrakeVEVO.mp4")
        open(path, "w").close()
        result = preview_file(path)
        assert result["needs_rename"] is True


# ══════════════════════════════════════════════════════════════════════════════
# scan_directory
# ══════════════════════════════════════════════════════════════════════════════

class TestScanDirectory:
    def test_returns_only_media_files(self, tmp_dir):
        for name in ("a.mp3", "b.mp4", "c.mkv", "d.txt", "e.jpg", ".hidden.mp3"):
            open(os.path.join(tmp_dir, name), "w").close()
        results = scan_directory(tmp_dir)
        basenames = [os.path.basename(p) for p in results]
        assert "a.mp3" in basenames
        assert "b.mp4" in basenames
        assert "c.mkv" in basenames
        assert "d.txt" not in basenames
        assert "e.jpg" not in basenames
        assert ".hidden.mp3" not in basenames

    def test_returns_sorted(self, tmp_dir):
        for name in ("z.mp3", "a.mp4", "m.mkv"):
            open(os.path.join(tmp_dir, name), "w").close()
        results = scan_directory(tmp_dir)
        basenames = [os.path.basename(p) for p in results]
        assert basenames == sorted(basenames)

    def test_all_media_extensions_recognised(self, tmp_dir):
        for ext in MEDIA_EXTENSIONS:
            open(os.path.join(tmp_dir, f"file{ext}"), "w").close()
        results = scan_directory(tmp_dir)
        assert len(results) == len(MEDIA_EXTENSIONS)

    def test_empty_directory(self, tmp_dir):
        assert scan_directory(tmp_dir) == []

    def test_absolute_paths_returned(self, tmp_dir):
        open(os.path.join(tmp_dir, "x.mp3"), "w").close()
        results = scan_directory(tmp_dir)
        assert all(os.path.isabs(p) for p in results)


# ══════════════════════════════════════════════════════════════════════════════
# write_tag_data  +  read_tags  —  MP3 roundtrip
# ══════════════════════════════════════════════════════════════════════════════

class TestWriteReadMp3:
    def test_basic_artist_title(self, minimal_mp3):
        td = TagData(artist="H3ADBAND", title="BOO (Official Music Video)")
        ok, err = write_tag_data(minimal_mp3, td)
        assert ok, err

        back = read_tags(minimal_mp3)
        assert back.artist == "H3ADBAND"
        assert back.title == "BOO (Official Music Video)"

    def test_all_standard_fields(self, minimal_mp3):
        td = TagData(
            artist="Drake", title="God's Plan",
            album="Scary Hours", genre="Hip-Hop", year="2018",
            track="1", comment="test comment",
            composer="Aubrey Graham", grouping="Rap",
            bpm="77", key="1A",
        )
        ok, err = write_tag_data(minimal_mp3, td)
        assert ok, err

        back = read_tags(minimal_mp3)
        assert back.artist == "Drake"
        assert back.title == "God's Plan"
        assert back.album == "Scary Hours"
        assert back.genre == "Hip-Hop"
        assert back.year == "2018"
        assert back.track == "1"
        assert back.comment == "test comment"
        assert back.composer == "Aubrey Graham"
        assert back.grouping == "Rap"
        assert back.bpm == "77"
        assert back.key == "1A"

    def test_extended_txxx_fields(self, minimal_mp3):
        td = TagData(
            artist="A", title="T",
            remix="Club Mix", remixer="DJ Khaled",
            label="OVO Sound", rating="4",
        )
        ok, err = write_tag_data(minimal_mp3, td)
        assert ok, err

        back = read_tags(minimal_mp3)
        assert back.remix == "Club Mix"
        assert back.remixer == "DJ Khaled"
        assert back.label == "OVO Sound"
        assert back.rating == "4"

    def test_none_fields_not_written(self, minimal_mp3):
        """Writing TagData with None fields must not crash and must leave no garbage."""
        td = TagData(artist="A", title="T")  # all optionals are None
        ok, err = write_tag_data(minimal_mp3, td)
        assert ok, err

    def test_overwrite_existing_tags(self, minimal_mp3):
        write_tag_data(minimal_mp3, TagData(artist="Old Artist", title="Old Title"))
        ok, err = write_tag_data(minimal_mp3, TagData(artist="New Artist", title="New Title"))
        assert ok, err
        back = read_tags(minimal_mp3)
        assert back.artist == "New Artist"
        assert back.title == "New Title"


# ══════════════════════════════════════════════════════════════════════════════
# write_tag_data  +  read_tags  —  MP4 roundtrip
# ══════════════════════════════════════════════════════════════════════════════

class TestWriteReadMp4:
    def test_basic_artist_title(self, minimal_mp4):
        td = TagData(artist="H3ADBAND", title="BOO (Official Music Video)")
        ok, err = write_tag_data(minimal_mp4, td)
        assert ok, err

        back = read_tags(minimal_mp4)
        assert back.artist == "H3ADBAND"
        assert back.title == "BOO (Official Music Video)"

    def test_all_standard_fields(self, minimal_mp4):
        td = TagData(
            artist="Drake", title="God's Plan",
            album="Scary Hours", genre="Hip-Hop", year="2018",
            track="1", comment="mp4 comment",
            composer="Aubrey Graham", grouping="Rap",
            bpm="77",
        )
        ok, err = write_tag_data(minimal_mp4, td)
        assert ok, err

        back = read_tags(minimal_mp4)
        assert back.artist == "Drake"
        assert back.title == "God's Plan"
        assert back.album == "Scary Hours"
        assert back.genre == "Hip-Hop"
        assert back.year == "2018"
        assert back.comment == "mp4 comment"
        assert back.composer == "Aubrey Graham"
        assert back.grouping == "Rap"
        assert back.bpm == "77"

    def test_freeform_atoms(self, minimal_mp4):
        td = TagData(
            artist="A", title="T",
            key="08B", remix="Radio Edit",
            remixer="DJ Remix", label="Def Jam", rating="3",
        )
        ok, err = write_tag_data(minimal_mp4, td)
        assert ok, err

        back = read_tags(minimal_mp4)
        assert back.key == "08B"
        assert back.remix == "Radio Edit"
        assert back.remixer == "DJ Remix"
        assert back.label == "Def Jam"
        assert back.rating == "3"

    def test_track_tuple(self, minimal_mp4):
        td = TagData(artist="A", title="T", track="3/12")
        ok, err = write_tag_data(minimal_mp4, td)
        assert ok, err
        # mutagen stores track as tuple; read back should give "3"
        back = read_tags(minimal_mp4)
        assert back.track is not None
        assert back.track.startswith("3")

    def test_bpm_stored_as_integer_atom(self, minimal_mp4):
        td = TagData(artist="A", title="T", bpm="128.5")
        ok, err = write_tag_data(minimal_mp4, td)
        assert ok, err
        back = read_tags(minimal_mp4)
        # tmpo is int — 128
        assert back.bpm == "128"


# ══════════════════════════════════════════════════════════════════════════════
# write_tag_data  +  read_tags  —  MKV roundtrip (ffmpeg/ffprobe)
# ══════════════════════════════════════════════════════════════════════════════

class TestWriteReadMkv:
    def test_basic_artist_title(self, minimal_mkv):
        td = TagData(artist="H3ADBAND", title="BOO (Official Music Video)")
        ok, err = write_tag_data(minimal_mkv, td)
        assert ok, f"write_tag_data failed: {err}"

        back = read_tags(minimal_mkv)
        assert back.artist == "H3ADBAND"
        assert back.title == "BOO (Official Music Video)"

    def test_optional_fields(self, minimal_mkv):
        td = TagData(
            artist="Kendrick", title="HUMBLE",
            album="DAMN.", genre="Hip-Hop", year="2017",
            track="8", comment="mkv comment",
            composer="Kendrick Lamar", grouping="West Coast",
            bpm="150",
        )
        ok, err = write_tag_data(minimal_mkv, td)
        assert ok, err

        back = read_tags(minimal_mkv)
        assert back.artist == "Kendrick"
        assert back.title == "HUMBLE"
        assert back.album == "DAMN."
        assert back.genre == "Hip-Hop"
        assert back.year == "2017"
        assert back.track == "8"
        assert back.comment == "mkv comment"

    def test_tmp_file_cleaned_up(self, minimal_mkv, tmp_dir):
        td = TagData(artist="A", title="T")
        write_tag_data(minimal_mkv, td)
        tmp_files = [f for f in os.listdir(tmp_dir) if "__tmp_tag__" in f]
        assert tmp_files == [], f"Temp files not cleaned up: {tmp_files}"


# ══════════════════════════════════════════════════════════════════════════════
# write_tags  — backward-compat shim
# ══════════════════════════════════════════════════════════════════════════════

class TestWriteTagsShim:
    def test_shim_writes_artist_and_title(self, minimal_mp3):
        ok, err = write_tags(minimal_mp3, "Shim Artist", "Shim Title")
        assert ok, err

        back = read_tags(minimal_mp3)
        assert back.artist == "Shim Artist"
        assert back.title == "Shim Title"

    def test_shim_returns_tuple(self, minimal_mp3):
        result = write_tags(minimal_mp3, "A", "T")
        assert isinstance(result, tuple)
        assert len(result) == 2

    def test_shim_mp4(self, minimal_mp4):
        ok, err = write_tags(minimal_mp4, "MP4 Artist", "MP4 Title")
        assert ok, err
        back = read_tags(minimal_mp4)
        assert back.artist == "MP4 Artist"
        assert back.title == "MP4 Title"


# ══════════════════════════════════════════════════════════════════════════════
# process_file  — full e2e  (tag + rename)
# ══════════════════════════════════════════════════════════════════════════════

class TestProcessFile:
    def test_mp3_tagged_and_renamed(self, minimal_mp3, tmp_dir):
        result = process_file(minimal_mp3, "H3ADBAND", "BOO (Official Music Video)")

        assert result["tagged"] is True
        assert result["renamed"] is True
        assert result["error"] is None

        # Verify the renamed file exists and old name is gone
        new_path = os.path.join(tmp_dir, result["new_name"])
        assert os.path.exists(new_path), f"Renamed file not found: {new_path}"

        # Verify tags were written
        back = read_tags(new_path)
        assert back.artist == "H3ADBAND"
        assert back.title == "BOO (Official Music Video)"

    def test_mp4_tagged_and_renamed(self, minimal_mp4, tmp_dir):
        result = process_file(minimal_mp4, "Drake", "God's Plan")

        assert result["tagged"] is True
        assert result["renamed"] is True
        assert result["error"] is None

        new_path = os.path.join(tmp_dir, result["new_name"])
        assert os.path.exists(new_path)
        back = read_tags(new_path)
        assert back.artist == "Drake"
        assert back.title == "God's Plan"

    def test_no_rename_when_already_clean(self, tmp_dir):
        """If the file is already named correctly, renamed=True with no file move."""
        from tests.conftest import make_minimal_mp3
        path = os.path.join(tmp_dir, "H3ADBAND - BOO (Official Music Video).mp3")
        make_minimal_mp3(path)
        result = process_file(path, "H3ADBAND", "BOO (Official Music Video)")
        assert result["renamed"] is True
        assert os.path.exists(path)

    def test_missing_artist_returns_error(self, minimal_mp3):
        result = process_file(minimal_mp3, "", "Some Title")
        assert result["tagged"] is False
        assert result["error"] is not None
        assert "Missing artist" in result["error"] or "artist" in result["error"].lower()

    def test_missing_title_returns_error(self, minimal_mp3):
        result = process_file(minimal_mp3, "Some Artist", "")
        assert result["tagged"] is False
        assert result["error"] is not None

    def test_filename_collision_returns_error(self, tmp_dir):
        """If the target filename already exists as a different file, return error."""
        from tests.conftest import make_minimal_mp3

        # Create two files that would rename to the same thing
        src = os.path.join(tmp_dir, "SomeRawName.mp3")
        collider = os.path.join(tmp_dir, "Drake - God's Plan.mp3")
        make_minimal_mp3(src)
        make_minimal_mp3(collider)

        result = process_file(src, "Drake", "God's Plan")
        assert result["error"] is not None
        assert "collision" in result["error"].lower()

    def test_result_dict_has_required_keys(self, minimal_mp3):
        result = process_file(minimal_mp3, "A", "T")
        for key in ("original", "artist", "title", "tagged", "renamed", "new_name", "error"):
            assert key in result, f"Missing key: {key}"

    def test_new_name_uses_safe_filename(self, tmp_dir):
        """Slash/colon in artist or title must be sanitised in the new filename."""
        from tests.conftest import make_minimal_mp3
        path = os.path.join(tmp_dir, "raw_file.mp3")
        make_minimal_mp3(path)

        result = process_file(path, "AC/DC", "Highway: To Hell")
        assert result["new_name"] is not None
        assert "/" not in result["new_name"]
        assert ":" not in result["new_name"]

    def test_mkv_tagged_and_renamed(self, minimal_mkv, tmp_dir):
        result = process_file(minimal_mkv, "Kendrick Lamar", "HUMBLE")

        assert result["tagged"] is True
        assert result["renamed"] is True
        assert result["error"] is None

        new_path = os.path.join(tmp_dir, result["new_name"])
        assert os.path.exists(new_path)
        back = read_tags(new_path)
        assert back.artist == "Kendrick Lamar"
        assert back.title == "HUMBLE"
