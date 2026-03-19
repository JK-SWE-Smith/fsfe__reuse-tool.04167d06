# SPDX-FileCopyrightText: 2017 Free Software Foundation Europe e.V. <https://fsfe.org>
#
# SPDX-License-Identifier: GPL-3.0-or-later

"""The REUSE Specification has a concept called Covered Files; files which must
contain licensing information. Some files in a project are not Covered Files,
and thus needn't contain licensing information. This module contains all that
logic.
"""

import contextlib
import logging
import os
import re
import stat
from collections.abc import Collection, Generator
from pathlib import Path
from typing import cast

from .types import StrPath
from .vcs import VCSStrategy

_LOGGER = logging.getLogger(__name__)

_IGNORE_DIR_PATTERNS = [
    re.compile(r"^\.git$"),
    re.compile(r"^\.hg$"),
    re.compile(r"^\.sl$"),  # Used by Sapling SCM
    re.compile(r"^LICENSES$"),
    re.compile(r"^\.reuse$"),
]

_IGNORE_MESON_PARENT_DIR_PATTERNS = [
    re.compile(r"^subprojects$"),
]

_IGNORE_FILE_PATTERNS = [
    # LICENSE, LICENSE-MIT, LICENSE.txt
    re.compile(r"^LICEN[CS]E([-\.].*)?$"),
    re.compile(r"^COPYING([-\.].*)?$"),
    # ".git" as file happens in submodules
    re.compile(r"^\.git$"),
    re.compile(r"^\.hgtags$"),
    re.compile(r".*\.license$"),
    re.compile(r"^REUSE\.toml$"),
    # Workaround for https://codeberg.org/fsfe/reuse-tool/issues/229
    re.compile(r"^CAL-1.0(-Combined-Work-Exception)?(\..+)?$"),
    re.compile(r"^SHL-2.1(\..+)?$"),
]

_IGNORE_SPDX_PATTERNS = [
    # SPDX files from
    # https://spdx.github.io/spdx-spec/conformance/#44-standard-data-format-requirements
    re.compile(r".*\.spdx$"),
    re.compile(r".*\.spdx.(rdf|json|xml|ya?ml)$"),
]

# Combine SPDX patterns into file patterns to ease default ignore usage
_IGNORE_FILE_PATTERNS.extend(_IGNORE_SPDX_PATTERNS)


def is_path_ignored(
    path: Path,
    subset_files: Collection[StrPath] | None = None,
    include_submodules: bool = False,
    include_meson_subprojects: bool = False,
    include_reuse_tomls: bool = False,
    vcs_strategy: VCSStrategy | None = None,
) -> bool:
    """Is *path* ignored by some mechanism?"""
    # pylint: disable=too-many-return-statements,too-many-branches
    name = path.name

    # Only stat the file once instead of multiple times.
    stat_result = path.lstat()

    # Symlink.
    if stat.S_ISLNK(stat_result.st_mode):
        _LOGGER.debug("skipping symlink '%s'", path)
        return True
    # File.
    if stat.S_ISREG(stat_result.st_mode):
        if subset_files is not None and path.resolve() not in subset_files:
            return True
        for pattern in _IGNORE_FILE_PATTERNS:
            if pattern.match(name) and (
                name != "REUSE.toml" or not include_reuse_tomls
            ):
                return True
        # Suppressing this error because I simply don't want to deal
        # with that here.
        with contextlib.suppress(OSError):
            if stat_result.st_size == 0:
                _LOGGER.debug("skipping 0-sized file '%s'", path)
                return True
    # Directory.
    elif stat.S_ISDIR(stat_result.st_mode):
        for pattern in _IGNORE_DIR_PATTERNS:
            if pattern.match(name):
                return True
        if not include_meson_subprojects:
            for pattern in _IGNORE_MESON_PARENT_DIR_PATTERNS:
                if pattern.match(path.parent.name):
                    _LOGGER.info(
                        "ignoring '%s' because it is a Meson subproject", path
                    )
                    return True
        if (
            not include_submodules
            and vcs_strategy
            and vcs_strategy.is_submodule(path)
        ):
            _LOGGER.info("ignoring '%s' because it is a submodule", path)
            return True

    if vcs_strategy and vcs_strategy.is_ignored(path):
        return True

    return False


def iter_files(directory: StrPath, subset_files: (Collection[StrPath] |
    None)=None, include_submodules: bool=False, include_meson_subprojects:
    bool=False, include_reuse_tomls: bool=False, vcs_strategy: (VCSStrategy |
    None)=None) ->Generator[Path, None, None]:
    """Yield all Covered Files in *directory* and its subdirectories according
    to the REUSE Specification.
    """
    directory = Path(directory)

    # Convert subset_files to Path objects for comparison in is_path_ignored
    subset_paths = None
    if subset_files is not None:
        subset_paths = {Path(f).resolve() for f in subset_files}

    # Walk the directory tree
    for root, _dirs, files in os.walk(directory):
        root_path = Path(root)

        # Check files
        for file_name in files:
            file_path = root_path / file_name
            if not is_path_ignored(
                file_path,
                subset_files=subset_paths,
                include_submodules=include_submodules,
                include_meson_subprojects=include_meson_subprojects,
                include_reuse_tomls=include_reuse_tomls,
                vcs_strategy=vcs_strategy,
            ):
                yield file_path

        # Check directories (for potential future traversal or empty dirs)
        for dir_name in _dirs:
            dir_path = root_path / dir_name
            if not is_path_ignored(
                dir_path,
                subset_files=subset_paths,
                include_submodules=include_submodules,
                include_meson_subprojects=include_meson_subprojects,
                include_reuse_tomls=include_reuse_tomls,
                vcs_strategy=vcs_strategy,
            ):
                # Directory is not ignored, os.walk will traverse it automatically
                pass
