# SPDX-FileCopyrightText: 2017 Free Software Foundation Europe e.V. <https://fsfe.org>
# SPDX-FileCopyrightText: 2022 Pietro Albini <pietro.albini@ferrous-systems.com>
#
# SPDX-License-Identifier: GPL-3.0-or-later

"""Click code for spdx subcommand."""

import contextlib
import logging
import sys

import click

from ..covered_files import _IGNORE_SPDX_PATTERNS
from ..i18n import _
from ..report import ProjectReport
from .common import ClickObj
from .main import main

_LOGGER = logging.getLogger(__name__)

_HELP = _("Generate an SPDX bill of materials.")


@main.command(name="spdx", help=_HELP)
@click.option(
    "--output",
    "-o",
    type=click.File("w", encoding="utf-8", lazy=True),
    # Default is stdout.
    default=None,
    help=_("File to write to."),
)
@click.option(
    "--add-license-concluded",
    is_flag=True,
    help=_(
        "Populate the LicenseConcluded field; note that reuse cannot guarantee"
        " that the field is accurate."
    ),
)
@click.option(
    "--add-licence-concluded",
    "add_license_concluded",
    hidden=True,
)
@click.option(
    "--creator-person",
    type=str,
    help=_("Name of the person signing off on the SPDX report."),
)
@click.option(
    "--creator-organization",
    help=_("Name of the organization signing off on the SPDX report."),
)
@click.option(
    "--creator-organisation",
    "creator_organization",
    hidden=True,
)
@click.pass_obj
def spdx(obj: ClickObj, output: click.File | None, add_license_concluded:
    bool, creator_person: (str | None), creator_organization: (str | None)
    ) ->None:
    # Build the list of creators
    creators = []
    if creator_person:
        creators.append(f"Person: {creator_person}")
    if creator_organization:
        creators.append(f"Organization: {creator_organization}")

    # Generate the SPDX report
    report = ProjectReport.from_project(obj, add_license_concluded=add_license_concluded)
    spdx_doc = report.to_spdx(creators=creators if creators else None)

    # Write to output
    if output is None:
        output = sys.stdout

    with contextlib.nullcontext(output) if output is sys.stdout else output:
        output.write(spdx_doc)
