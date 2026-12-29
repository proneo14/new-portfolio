# new-portfolio

Work in progress: a night scene drives into a parking bay on load, then scrolling runs a burnout and launch.

- `blender/burnout.blend`: the whole animation, frames 1-258. Keep `marks/` and `smoke/` beside it. Press Space to play.
- `blender/outro.blend`: the closing road scene.
- `www/`: the page. Run `python tools/serve.py` and open http://localhost:4310.
- `tools/scene.py`, `outro.py`, `smoke.py`: build and render the scenes; `encode.sh` turns frames into what the page loads; `check.mjs` tests the page.

Car model credit and licence: `model/CREDIT.txt`.
