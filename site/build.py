#!/usr/bin/env python3
"""Builds dist/worker.js: the worker with the website page and logo baked in.
Usage: build.py <page.html> <logo.png>"""
import base64, json, os, sys
page, logo = sys.argv[1], sys.argv[2]
here = os.path.dirname(os.path.abspath(__file__))
src = open(os.path.join(here, 'worker.js'), encoding='utf-8').read()
src = src.replace('__PAGE__', json.dumps(open(page, encoding='utf-8').read()), 1)
src = src.replace('__LOGO__', json.dumps(base64.b64encode(open(logo, 'rb').read()).decode()), 1)
os.makedirs(os.path.join(here, 'dist'), exist_ok=True)
open(os.path.join(here, 'dist', 'worker.js'), 'w', encoding='utf-8').write(src)
print('built dist/worker.js', len(src), 'bytes')
