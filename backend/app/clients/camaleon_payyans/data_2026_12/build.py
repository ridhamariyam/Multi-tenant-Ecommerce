"""Embed data.json and Camaleon's logo + square icon into prod_data.py -> prod_data.built.py.

python backend/app/clients/camaleon_payyans/data_2026_12/build.py   (from the repo root)
"""
import base64
import pathlib

here = pathlib.Path(__file__).parent
client = here.parents[4] / "storefront-frontend/src/clients/camaleon-payyans"
s = (here / "prod_data.py").read_text()
for key, f in (("__DATA__", here / "data.json"), ("__LOGO__", client / "logo.png"), ("__ICON__", client / "logo-square.png")):
    s = s.replace(key, base64.b64encode(f.read_bytes()).decode())
(here / "prod_data.built.py").write_text(s)
print(len(s), "bytes ->", here / "prod_data.built.py")
