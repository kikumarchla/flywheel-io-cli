"""Export template model and validators."""
import enum
import itertools
import re
import typing as t
from fnmatch import fnmatch

from fw_utils import (
    Filter,
    Filters,
    NumberFilter,
    SetFilter,
    SizeFilter,
    StringFilter,
    TimeFilter,
    Tokenizer,
)
from pydantic import BaseModel, Field, root_validator

# fields that can be used in path templates
FIELDS: t.List[str] = [
    "project._id",
    "project.label",
    "subject._id",
    "subject.label",
    "subject.firstname",
    "subject.lastname",
    "subject.mlset",
    "subject.sex",
    "session._id",
    "session.uid",
    "session.label",
    "session.age",
    "session.weight",
    "session.operator",
    "session.timestamp",
    "acquisition._id",
    "acquisition.uid",
    "acquisition.label",
    "acquisition.timestamp",
    "file.name",
    "file.type",
    "file.size",
    "file.modality",
    "file.info.*",
]


# fields that can be filtered on using type-specific expressions
FILTERS = {
    "project._id": StringFilter,
    "project.label": StringFilter,
    "subject._id": StringFilter,
    "subject.label": StringFilter,
    "subject.firstname": StringFilter,
    "subject.lastname": StringFilter,
    "subject.mlset": StringFilter,
    "subject.sex": StringFilter,
    "subject.tags": SetFilter,
    "session._id": StringFilter,
    "session.label": StringFilter,
    "session.uid": StringFilter,
    "session.age": NumberFilter,
    "session.weight": NumberFilter,
    "session.operator": StringFilter,
    "session.tags": SetFilter,
    "session.timestamp": TimeFilter,
    "acquisition._id": StringFilter,
    "acquisition.label": StringFilter,
    "acquisition.uid": StringFilter,
    "acquisition.tags": SetFilter,
    "acquisition.timestamp": TimeFilter,
    re.compile(r"file\.classification.*?"): SetFilter,
    "file.name": StringFilter,
    "file.type": StringFilter,
    "file.size": SizeFilter,
    "file.modality": StringFilter,
    "file.tags": SetFilter,
    re.compile(r"file\.info\..*?"): StringFilter,
}


def generate_aliases() -> t.Dict[str, str]:
    """Generate additional field aliases / shorthands."""
    aliases = {
        "file": "file.name",
        "name": "file.name",
        "type": "file.type",
        "size": "file.size",
        "modality": "file.modality",
        "timestamp": "acquisition.timestamp",
    }
    shortcuts = {
        "": "label",
        "id": "_id",
        "prj": "project",
        "sub": "subject",
        "ses": "session",
        "acq": "acquisition",
    }

    for field in FILTERS:
        field = t.cast(str, field.pattern if isinstance(field, re.Pattern) else field)
        parts_aliases = []
        for part in field.split("."):
            parts_aliases.append(
                [k for k, v in shortcuts.items() if v == part] + [part]
            )
        for key_parts in itertools.product(*parts_aliases):
            key = ".".join(key_parts).strip(".")
            if key != field:
                aliases[key] = field
    return aliases


ALIASES = generate_aliases()


class Level(str, enum.Enum):
    """Flywheel hierarchy levels with files."""

    project = "project"
    subject = "subject"
    session = "session"
    acquisition = "acquisition"


DEFAULT_PATH_TEMPLATES = {
    Level.project: "{file}",
    Level.subject: "{subject}/{file}",
    Level.session: "{subject}/{session}/{file}",
    Level.acquisition: "{subject}/{session}/{acquisition}/{file}",
}


class Template(BaseModel):
    """Export Template model."""

    level: Level = Field(
        Level.acquisition,
        title="Flywheel hierarchy level to export files from",
    )

    include: Filters = Field(
        title=(
            "Include filters - if given, "
            "only include files matching at least one include filter"
        ),
        example=["type=dicom"],
    )

    exclude: Filters = Field(
        title=(
            "Exclude filters - if given, "
            "exclude files matching any of the exclude filters"
        ),
        example=["session.label=~test"],
    )

    path: t.Optional[str] = Field(
        title="Export path template",
        example=DEFAULT_PATH_TEMPLATES[Level.acquisition],
    )

    unzip: bool = Field(
        True,
        title="Extract zipped files when exporting",
    )

    unzip_paths: t.Literal["original", "underscore", "basename"] = Field(
        "original",
        title="Zip member naming strategy to use with unzip",
    )

    @root_validator(skip_on_failure=True)
    @classmethod
    def validate_fields(cls, values: dict) -> dict:
        """Validate the path template and the include/exclude filters."""
        level = Level(values["level"])
        if not values["path"]:
            values["path"] = DEFAULT_PATH_TEMPLATES[level]
        values["include"], values["exclude"] = validate_filters(
            level, include=values["include"], exclude=values["exclude"]
        )
        values["path"] = validate_path_template(level, values["path"])
        return values


def validate_filters(level: Level, **kwargs) -> t.Tuple[Filters, Filters]:
    """Validate and canonize filters."""
    filt = Filter(FILTERS, aliases=ALIASES, **kwargs)

    def validate_field(field: str):
        levels = [lvl.value for lvl in Level]
        allowed = levels[1 : levels.index(level) + 1] + ["file"]
        if field.split(".")[0] not in allowed:
            msg = f"unexpected field: {field}, expected {allowed!r} prefixed fields"
            raise ValueError(msg)

    for expr in filt.include:
        for key in expr.keys:
            validate_field(key)
    for expr in filt.exclude:
        for key in expr.keys:
            validate_field(key)
    return [str(expr) for expr in filt.include], [str(expr) for expr in filt.exclude]


def validate_path_template(level: Level, path_template: str) -> str:
    """Validate and canonize export path template."""

    def validate_field(field: str):
        prefix = field.split(".")[0]
        if not any(fnmatch(field, f) for f in FIELDS):
            raise ValueError(f"unexpected field: {field}")
        levels = [lvl.value for lvl in Level]
        allowed = levels[: levels.index(level) + 1] + ["file"]
        if prefix not in allowed:
            msg = f"unexpected field: {field}, expected {allowed!r} prefixed fields"
            raise ValueError(msg)

    tokens = Tokenizer(path_template)
    result = ""
    for token in tokens:
        if token in ("\\{", "\\}"):
            result += token
        elif token == "{":
            result += token
            expr = tokens.get_until("}")
            parsed = []
            for field, fmt in parse_expression(expr):
                field = ALIASES.get(field, field)
                validate_field(field)
                if fmt and not field.endswith("timestamp"):  # pragma: no cover
                    raise ValueError("only timestamp fields can be formatted")
                if fmt:  # pragma: no cover
                    parsed.append(f"{field}:{fmt}")
                else:
                    parsed.append(field)
            result += "|".join(parsed)
            result += "}"
        else:
            result += token
    return result


def parse_expression(expr: str) -> t.Iterable[t.Tuple[str, str]]:  # pragma: no cover
    """Parse template expression."""
    tokens = Tokenizer(expr)
    field = fmt = ""
    read_fmt = False
    for token in tokens:
        if token == ":":
            if not field:
                raise ValueError("unexpected char :, expected a field")
            read_fmt = True
        elif token == "|":
            if not field:
                raise ValueError("unexpected char |, expected a field")
            yield field, fmt
            field = fmt = ""
            read_fmt = False
        elif read_fmt:
            fmt += token
        else:
            field += token
    if not field:
        raise ValueError("unexpected end of expression")
    yield field, fmt
