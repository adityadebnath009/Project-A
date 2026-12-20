from __future__ import annotations

from pr_intelligence.mcp_server.diff_processor import (
    annotate_patch,
    process_changed_files,
    should_skip_file,
)


def test_annotate_patch_tracks_line_numbers_across_hunks() -> None:
    patch = "\n".join(
        [
            "@@ -10,3 +20,4 @@ def foo():",
            " line_a",
            "-old_line",
            "+new_line_1",
            "+new_line_2",
            " line_b",
            "@@ -40 +50 @@ def bar():",
            "-x = 1",
            "+x = 2",
            "\\ No newline at end of file",
        ]
    )

    annotated, changed_lines = annotate_patch(patch)

    assert changed_lines == [21, 22, 50]
    assert "  20 |  line_a" in annotated
    assert "     | -old_line" in annotated
    assert "  21 | +new_line_1" in annotated
    assert "  22 | +new_line_2" in annotated
    assert "  23 |  line_b" in annotated
    assert "  50 | +x = 2" in annotated
    assert "     | \\ No newline at end of file" in annotated


def test_should_skip_file_filters_noise_and_binaries() -> None:
    sample_patch = "@@ -1 +1 @@\n+x"

    assert should_skip_file("frontend/package-lock.json", sample_patch) == "lockfile"
    assert should_skip_file("uv.lock", sample_patch) == "lockfile"
    assert should_skip_file("static/app.min.js", sample_patch) == "generated_or_minified"
    assert should_skip_file("proto/api_pb2.py", sample_patch) == "generated_or_minified"
    assert should_skip_file("assets/logo.png", None) == "binary_or_too_large"
    assert should_skip_file("empty.txt", "") == "binary_or_too_large"
    assert should_skip_file("src/auth.py", sample_patch) is None


def test_process_changed_files_skips_and_truncates_cleanly() -> None:
    big_patch = "@@ -1,3 +1,3 @@\n" + "\n".join(
        f"+value_{i} = {i}" for i in range(20)
    )
    raw_files = [
        {
            "filename": "package-lock.json",
            "status": "modified",
            "additions": 100,
            "deletions": 50,
            "patch": "@@ -1 +1 @@\n+x",
        },
        {
            "filename": "a.py",
            "status": "modified",
            "additions": 20,
            "deletions": 0,
            "patch": big_patch,
        },
        {
            "filename": "b.py",
            "status": "added",
            "additions": 20,
            "deletions": 0,
            "patch": big_patch,
        },
    ]

    diff = process_changed_files("acme", "demo", 7, raw_files, max_diff_chars=120)

    assert diff.truncated is True
    assert diff.total_diff_chars <= 120
    assert "package-lock.json" in diff.skipped_files
    assert "b.py" in diff.skipped_files

    a_file = next(f for f in diff.files if f.filename == "a.py")
    assert a_file.line_numbered_patch.endswith("[diff truncated]")
    # changed_lines only includes line numbers that survived truncation
    for line_no in a_file.changed_lines:
        assert f"{line_no:4d} | +" in a_file.line_numbered_patch
