"""Shared dashboard presentation; business logic stays in app.py."""
from html import escape
from pathlib import Path
import streamlit as st

PAGES = ['Overview', 'Historical analysis', 'Economic indicators',
         'Relationship analysis', 'Model performance', 'Data explorer', 'Data status', 'Data architecture']
ICONS = ['◫', '⌁', '▤', '⋈', '▥', '▦', '↻', '◇']


def apply_theme():
    css = (Path(__file__).parent / 'dashboard.css').read_text(encoding='utf-8')
    st.markdown(f'<style>{css}</style>', unsafe_allow_html=True)


def page_header(page, origin, model):
    st.markdown(f'''<div class="workspace-header">
      <div><span class="workspace-breadcrumb">Inflation Observatory / Philippines</span>
      <div class="workspace-title">{escape(page)}</div></div>
      <span class="workspace-status"><span></span> Research prototype</span>
    </div><div class="workspace-toolbar">
      <span>Monthly headline inflation</span>
      <span class="toolbar-detail">{escape(model)}<span class="toolbar-separator">|</span>Forecast origin · {origin:%b %Y}</span>
    </div>''', unsafe_allow_html=True)
