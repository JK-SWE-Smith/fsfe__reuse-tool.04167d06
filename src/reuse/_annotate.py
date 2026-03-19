# SPDX-FileCopyrightText: 2019 Free Software Foundation Europe e.V. <https://fsfe.org>
# SPDX-FileCopyrightText: 2019 Kirill Elagin <kirelagin@gmail.com>
# SPDX-FileCopyrightText: 2019 Stefan Bakker <s.bakker777@gmail.com>
# SPDX-FileCopyrightText: 2020 Dmitry Bogatov
# SPDX-FileCopyrightText: 2021 Alliander N.V. <https://alliander.com>
# SPDX-FileCopyrightText: 2021 Alvar Penning
# SPDX-FileCopyrightText: 2021 Robin Vobruba <hoijui.quaero@gmail.com>
# SPDX-FileCopyrightText: 2022 Carmen Bianca Bakker <carmenbianca@fsfe.org>
# SPDX-FileCopyrightText: 2022 Florian Snow <florian@familysnow.net>
# SPDX-FileCopyrightText: 2022 Yaman Qalieh
# SPDX-FileCopyrightText: 2024 Rivos Inc.
# SPDX-FileCopyrightText: © 2020 Liferay, Inc. <https://liferay.com>
#
# SPDX-License-Identifier: GPL-3.0-or-later

"""Functions for the CLI portion of manipulating headers."""

import logging
import sys
from typing import IO, cast

from jinja2 import Environment, FileSystemLoader, Template
from jinja2.exceptions import TemplateNotFound

from ._util import _determine_license_suffix_path
from .comment import (
    NAME_STYLE_MAP,
    CommentStyle,
    EmptyCommentStyle,
    get_comment_style,
)
from .copyright import ReuseInfo
from .exceptions import CommentCreateError, MissingReuseInfoError
from .extract import contains_reuse_info
from .header import add_new_header, find_and_replace_header
from .i18n import _
from .project import Project
from .types import StrPath

_LOGGER = logging.getLogger(__name__)


def find_template(project: Project, name: str) -> Template:
    """Find a template given a name.

    Raises:
        TemplateNotFound: if template could not be found.
    """
    template_dir = project.root / ".reuse/templates"
    env = Environment(
        loader=FileSystemLoader(str(template_dir)), trim_blocks=True
    )

    names = [name]
    if not name.endswith(".jinja2"):
        names.append(f"{name}.jinja2")
    if not name.endswith(".commented.jinja2"):
        names.append(f"{name}.commented.jinja2")

    for item in names:
        try:
            return env.get_template(item)
        except TemplateNotFound:
            pass
    raise TemplateNotFound(name)


def add_header_to_file(path: StrPath, reuse_info: ReuseInfo, template: (
    Template | None), template_is_commented: bool, style: (str | None),
    encoding: str='utf-8', newline: str='\n', force_multi: bool=False,
    skip_existing: bool=False, skip_unrecognised: bool=False,
    fallback_dot_license: bool=False, merge_copyrights: bool=False, replace:
    bool=True, out: IO[str]=sys.stdout) -> int:
    """Helper function."""
    # Determine comment style
    comment_style = get_comment_style(path, style)

    if comment_style is None:
        if skip_unrecognised:
            return 0
        raise CommentCreateError(_("Could not determine comment style"))

    # Check if file already contains reuse info
    if skip_existing and contains_reuse_info(path, encoding):
        return 0

    # Add or replace header
    if replace:
        new_content = find_and_replace_header(
            path,
            reuse_info,
            template,
            template_is_commented,
            comment_style,
            encoding,
            newline,
            force_multi,
            fallback_dot_license,
            merge_copyrights,
        )
    else:
        new_content = add_new_header(
            path,
            reuse_info,
            template,
            template_is_commented,
            comment_style,
            encoding,
            newline,
            force_multi,
            fallback_dot_license,
            merge_copyrights,
        )

    # Write to output
    out.write(new_content)

    return 0
