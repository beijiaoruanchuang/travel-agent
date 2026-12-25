"""Explicit opt-in for evidence inference, independent of web search."""
import getpass
import os
import sys
from functools import partial

from .opinions import qianfan, siliconflow

DEFAULT_MODEL = "Qwen/Qwen3.6-35B-A3B"


def add_options(parser):
    parser.add_argument("--provider", choices=("siliconflow", "qianfan"))
    parser.add_argument("--model", help="Override model ID. Alone selects legacy Qianfan.")


def key(name):
    value = os.getenv(name, "").strip()
    if not value and sys.stdin.isatty():
        value = getpass.getpass(f"{name}: ").strip()
    return value


def configure(parser, args, *, check=False):
    provider = args.provider or ("qianfan" if args.model else "siliconflow" if check else None)
    if provider == "qianfan" and not args.model:
        parser.error("Qianfan needs --model")
    if not check and provider and not args.web:
        parser.error("inference requires --web")
    search = key("QIANFAN_API_KEY") if (args.public if check else args.web) or provider == "qianfan" else None
    if provider == "siliconflow":
        return search, partial(siliconflow, key("SILICONFLOW_API_KEY"), args.model or DEFAULT_MODEL)
    return search, partial(qianfan, search, args.model) if provider else None
