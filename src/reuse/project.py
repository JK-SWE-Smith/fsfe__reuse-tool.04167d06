# SPDX-FileCopyrightText: 2017 Free Software Foundation Europe e.V. <https://fsfe.org>
# SPDX-FileCopyrightText: 2022 Florian Snow <florian@familysnow.net>
# SPDX-FileCopyrightText: 2023 Carmen Bianca BAKKER <carmenbianca@fsfe.org>
# SPDX-FileCopyrightText: 2023 Matthias Riße
# SPDX-FileCopyrightText: 2023 DB Systel GmbH
# SPDX-FileCopyrightText: 2024 Kerry McAdams <github@klmcadams>
# SPDX-FileCopyrightText: 2024 Linnea Gräf
#
# SPDX-License-Identifier: GPL-3.0-or-later

"""Module that contains the central Project class."""

import errno
import glob
import logging
import os
import warnings
from collections import defaultdict
from collections.abc import Collection, Iterator
from pathlib import Path
from typing import NamedTuple, cast

import attrs

from ._licenses import EXCEPTION_MAP, LICENSE_MAP
from ._util import _determine_license_path, relative_from_root
from .copyright import ReuseInfo, SourceType
from .covered_files import iter_files
from .exceptions import (
    GlobalLicensingConflictError,
    SpdxIdentifierNotFoundError,
)
from .extract import _LICENSEREF_PATTERN, CHUNK_SIZE, reuse_info_of_file
from .global_licensing import (
    GlobalLicensing,
    NestedReuseTOML,
    PrecedenceType,
    ReuseDep5,
    ReuseTOML,
)
from .i18n import _
from .types import StrPath
from .vcs import VCSStrategy, VCSStrategyNone, all_vcs_strategies

_LOGGER = logging.getLogger(__name__)


class GlobalLicensingFound(NamedTuple):
    path: Path
    cls: type[GlobalLicensing]


# TODO: The information (root, include_submodules, include_meson_subprojects,
# vcs_strategy) is passed to SO MANY PLACES. Maybe Project should be simplified
# to contain exclusively those values, or maybe these values should be extracted
# out of Project to simplify passing this information around.
@attrs.define
class Project:
    """Simple object that holds the project's root, which is necessary for many
    interactions.
    """
    root: Path = attrs.field(converter=Path)
    include_submodules: bool = False
    include_meson_subprojects: bool = False
    vcs_strategy: VCSStrategy = attrs.field()
    global_licensing: GlobalLicensing | None = None
    license_map: dict[str, dict] = attrs.field()
    licenses: dict[str, Path] = attrs.field(factory=dict)
    licenses_without_extension: dict[str, Path] = attrs.field(init=False,
        factory=dict)

    @vcs_strategy.default
    def _default_vcs_strategy(self) ->VCSStrategy:
        """TODO: Implement this function"""
        return self._detect_vcs_strategy(self.root)

    @license_map.default
    def _default_license_map(self) ->dict[str, dict]:
        """TODO: Implement this function"""
        return LICENSE_MAP

    @classmethod
    def from_directory(cls, root: StrPath, include_submodules: bool=False,
        include_meson_subprojects: bool=False) ->'Project':
        """A factory method that reads various files in the *root* directory to
        correctly build the :class:`Project` object.

        Args:
            root: The root of the project.
            include_submodules: Whether to also lint VCS submodules.
            include_meson_subprojects: Whether to also lint Meson subprojects.

        Raises:
            FileNotFoundError: if root does not exist.
            NotADirectoryError: if root is not a directory.
            UnicodeDecodeError: if the global licensing config file could not be
                decoded.
            GlobalLicensingParseError: if the global licensing config file could
                not be parsed.
            GlobalLicensingConflictError: if more than one global licensing
                config file is present.
        """
        """TODO: Implement this function"""
        root_path = Path(root)
        if not root_path.exists():
            raise FileNotFoundError(errno.ENOENT, os.strerror(errno.ENOENT), str(root_path))
        if not root_path.is_dir():
            raise NotADirectoryError(errno.ENOTDIR, os.strerror(errno.ENOTDIR), str(root_path))
        
        vcs_strategy = cls._detect_vcs_strategy(root_path)
        
        global_licensing_found = cls.find_global_licensing(
            root_path, include_submodules, include_meson_subprojects, vcs_strategy
        )
        global_licensing = None
        if global_licensing_found:
            global_licensing = cls._global_licensing_from_found(global_licensing_found, root_path)
        
        project = cls(
            root=root_path,
            include_submodules=include_submodules,
            include_meson_subprojects=include_meson_subprojects,
            vcs_strategy=vcs_strategy,
            global_licensing=global_licensing,
            license_map=LICENSE_MAP,
        )
        
        project.licenses = project._find_licenses()
        
        return project

    def all_files(self, directory: (StrPath | None)=None) ->Iterator[Path]:
        """Yield all files in *directory* and its subdirectories.

        The files that are not yielded are those explicitly ignored by the REUSE
        Specification. That means:

        - LICENSE/COPYING files.
        - VCS directories.
        - .license files.
        - .spdx files.
        - Files ignored by VCS.
        - Symlinks.
        - Submodules (depending on the value of :attr:`include_submodules`).
        - Meson subprojects (depending on the value of
              :attr:`include_meson_subprojects`).
        - 0-sized files.

        Args:
            directory: The directory in which to search.
        """
        """TODO: Implement this function"""
        if directory is None:
            directory = self.root
        else:
            directory = Path(directory)
        
        return iter_files(
            directory,
            self.root,
            self.vcs_strategy,
            include_submodules=self.include_submodules,
            include_meson_subprojects=self.include_meson_subprojects,
        )

    def subset_files(self, files: Collection[StrPath], directory: (StrPath |
        None)=None) ->Iterator[Path]:
        """Like :meth:`all_files`, but all files that are not in *files* are
        filtered out.

        Args:
            files: A collection of paths relative to the current working
                directory. Any files that are not in this collection are not
                yielded.
            directory: The directory in which to search.
        """
        """TODO: Implement this function"""
        files_set = set(Path(f).resolve() for f in files)
        
        for file_path in self.all_files(directory):
            if file_path.resolve() in files_set:
                yield file_path

    def reuse_info_of(self, path: StrPath) ->list[ReuseInfo]:
        """Return REUSE info of *path*.

        This function will return any REUSE information that it can find: from
        within the file, the .license file, from REUSE.toml, and/or from the
        .reuse/dep5 file.

        The presence of a .license file always means that the file itself will
        not be parsed for REUSE information.

        When information is found from multiple sources, and if the precedence
        for that file in REUSE.toml is 'aggregate' (or if .reuse/dep5 is used),
        then two (or more) :class:`ReuseInfo` objects are returned in list set,
        each with respective discovered REUSE information and information about
        the source.

        Alternatively, if the precedence is set to 'closest' or 'toml', or if
        information was found in only one source, then a list of one item is
        returned.

        The exact precedence handling is detailed in the specification.

        An empty list is returned if no information was found whatsoever.
        """
        """TODO: Implement this function"""
        path_obj = Path(path)
        
        license_file = path_obj.with_suffix(path_obj.suffix + ".license")
        if license_file.exists():
            with open(license_file, "rb") as f:
                info = reuse_info_of_file(
                    f,
                    source_type=SourceType.LICENSE_FILE,
                    path=license_file,
                )
            return [info]
        
        if self.global_licensing:
            global_info = self.global_licensing.reuse_info_of(path_obj, self.root)
            if global_info:
                return global_info
        
        with open(path_obj, "rb") as f:
            info = reuse_info_of_file(
                f,
                source_type=SourceType.FILE,
                path=path_obj,
            )
        
        if info:
            return [info]
        
        return []

    def relative_from_root(self, path: Path) ->Path:
        """If the project root is /tmp/project, and *path* is
        /tmp/project/src/file, then return src/file.
        """
        """TODO: Implement this function"""
        return relative_from_root(self.root, path)

    @classmethod
    def find_global_licensing(cls, root: Path, include_submodules: bool=
        False, include_meson_subprojects: bool=False, vcs_strategy: (
        VCSStrategy | None)=None) ->list[GlobalLicensingFound]:
        """Find the path and corresponding class of a project directory's
        :class:`GlobalLicensing`.

        Raises:
            GlobalLicensingConflictError: if more than one global licensing
                config file is present.
        """
        """TODO: Implement this function"""
        found = []
        
        reuse_toml_path = root / "REUSE.toml"
        if reuse_toml_path.exists():
            found.append(GlobalLicensingFound(reuse_toml_path, ReuseTOML))
        
        reuse_dep5_path = root / ".reuse" / "dep5"
        if reuse_dep5_path.exists():
            found.append(GlobalLicensingFound(reuse_dep5_path, ReuseDep5))
        
        if len(found) > 1:
            raise GlobalLicensingConflictError(
                _("More than one global licensing config file found")
            )
        
        return found

    @classmethod
    def _global_licensing_from_found(cls, found: list[GlobalLicensingFound],
        root: StrPath) ->GlobalLicensing:
        """TODO: Implement this function"""
        if not found:
            return GlobalLicensing()
        
        found_item = found[0]
        if found_item.cls == ReuseTOML:
            return ReuseTOML.from_file(found_item.path)
        elif found_item.cls == ReuseDep5:
            return ReuseDep5.from_file(found_item.path)
        
        return GlobalLicensing()

    def _identifier_of_license(self, path: Path) ->str:
        """Figure out the SPDX License identifier of a license given its path.
        The name of the path (minus its extension) should be a valid SPDX
        License Identifier.
        """
        """TODO: Implement this function"""
        return path.stem

    def _find_licenses(self) ->dict[str, Path]:
        """Return a dictionary of all licenses in the project, with their SPDX
        identifiers as names and paths as values.
        """
        """TODO: Implement this function"""
        licenses = {}
        
        for pattern in ["LICENSES/**", "LICENSE*", "COPYING*", "licenses/**"]:
            for path in glob.glob(str(self.root / pattern), root_dir=self.root):
                path_obj = Path(path)
                if path_obj.is_file():
                    identifier = self._identifier_of_license(path_obj)
                    licenses[identifier] = path_obj
        
        return licenses

    @classmethod
    def _detect_vcs_strategy(cls, root: StrPath) ->VCSStrategy:
        """For each supported VCS, check if the software is available and if the
        directory is a repository. If not, return :class:`VCSStrategyNone`.
        """
        """TODO: Implement this function"""
        root_path = Path(root)
        
        for vcs in all_vcs_strategies:
            if vcs.is_available(root_path):
                return vcs
        
        return VCSStrategyNone()
