"""Run the game: python main.py  (also the entry point for the pygbag web build)"""
import asyncio

# pygbag only loads the WebAssembly builds of pygame and sqlite3 when main.py imports them directly.
import pygame  # noqa: F401
import sqlite3  # noqa: F401

from career_zero.app import main_async

asyncio.run(main_async())
