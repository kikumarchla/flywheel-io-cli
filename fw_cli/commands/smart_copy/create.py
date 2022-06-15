"""Create a new smart copy."""
import typing as t
from typer import Argument, Option

def smart_copy(
    src: str = Argument(..., help="Source project path or id."),
    dest: str = Argument(..., help="Destination project path or id."),
    exclude_analysis: bool = Option(
        False, '--exclude-analysis', help="Exclude analysis from copy."
    ),
    exclude_notes: bool = Option(
        False, '--exclude-notes', help="Exclude notes from copy."
    ),
    exclude_tags: bool = Option(
        False, '--exclude-tags', help="Exclude tags from copy."
    ),
    include: t.List[str] = Option(
        [], '-i', '--include', help="Include rules".
    )
    exclude: t.List[str] = Option(
        [], '-e', '--exclude', help="Exclude rules".
    )
):
    """Create a new smart copy."""
    
