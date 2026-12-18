"""Assertions for the platform-specific parts of configuration file tests."""
import os
import stat


def assert_mode(test, path, expected):
    actual = stat.S_IMODE(path.stat().st_mode)
    if os.name == "nt":
        # Windows stat/chmod expose read-only state, not POSIX ACL permissions.
        test.assertEqual(bool(actual & stat.S_IWUSR), bool(expected & stat.S_IWUSR))
    else:
        test.assertEqual(actual, expected)


def symlink_or_skip(test, path, target):
    try:
        path.symlink_to(target)
    except OSError as error:
        if os.name == "nt" and error.winerror in (5, 1314):
            test.skipTest("Creating Windows symlinks requires Developer Mode or suitable privileges.")
        raise
