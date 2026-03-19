# SPDX-FileCopyrightText: 2024 Free Software Foundation Europe e.V. <https://fsfe.org>
#
# SPDX-License-Identifier: GPL-3.0-or-later

"""Utilities that are common to multiple CLI commands."""

from collections.abc import Mapping
from dataclasses import dataclass
from functools import cached_property
from pathlib import Path
from typing import Any

import click

from ..copyright import SpdxExpression
from ..exceptions import GlobalLicensingConflictError, GlobalLicensingParseError
from ..i18n import _
from ..project import Project
from ..vcs import find_root


@dataclass()
class ClickObj:
    """A dataclass holding necessary context and options."""

    root: Path | None = None
    include_submodules: bool = False
    include_meson_subprojects: bool = False
    no_multiprocessing: bool = True

    @cached_property
    def project(self) -> Project:
        """Generate a project object on demand."""
        root = self.root
        if root is None:
            root = find_root()
        if root is None:
            root = Path.cwd()

        try:
            return Project.from_directory(
                root,
                include_submodules=self.include_submodules,
                include_meson_subprojects=self.include_meson_subprojects,
            )
        # FileNotFoundError and NotADirectoryError don't need to be caught
        # because argparse already made sure of these things.
        except GlobalLicensingParseError as error:
            raise click.UsageError(
                _(
                    "'{path}' could not be parsed. We received the"
                    " following error message: {message}"
                ).format(path=error.source, message=str(error))
            ) from error

        except (GlobalLicensingConflictError, OSError) as error:
            raise click.UsageError(str(error)) from error


class MutexOption(click.Option):
    """Enable declaring mutually exclusive options."""

    def __init__(self, *args: Any, **kwargs: Any):
        """Initialize the MutexOption."""
        self.mutually_exclusive = kwargs.pop("mutually_exclusive", None)
        super().__init__(*args, **kwargs)

    @staticmethod
    def _get_long_name(ctx: click.Context, name: str) -> str:
        """Given the option name, get the long name of the option.

        For example, 'output' return '--output'.
        """
        if name.startswith("--"):
            return name
        return f"--{name}"

    def handle_parse_result(
        self, ctx: click.Context, opts: Mapping[str, Any], args: list[str]
    ) -> tuple[Any, list[str]]:
        """Handle the parse result and check for mutually exclusive options."""
        # Check if this option was actually provided
        if self.name is not None and self.name in opts:
            # If there are mutually exclusive options, check if any were provided
            if self.mutually_exclusive is not None:
                for exclusive_option in self.mutually_exclusive:
                    if exclusive_option in opts:
                        # Get the long names for both options
                        our_name = self._get_long_name(ctx, self.name)
                        other_name = self._get_long_name(ctx, exclusive_option)
                        raise click.UsageError(
                            _("{opt1} and {opt2} are mutually exclusive.").format(
                                opt1=our_name, opt2=other_name
                            )
                        )

        return super().handle_parse_result(ctx, opts, args)


def spdx_identifier(text: str) -> SpdxExpression:
    """Factory for creating SPDX expressions."""
    expression = SpdxExpression(text)
    if not expression.is_valid:
        raise click.UsageError(
            _("'{}' is not a valid SPDX expression.").format(text)
        )
    return expression
