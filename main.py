"""Run the game: python main.py  (also the entry point for the pygbag web build)"""
import asyncio

from career_zero.app import main_async

asyncio.run(main_async())
