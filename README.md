# দলীলসহ নামাযের মাসায়েল — online reader

The Cloudflare Pages-ready static site is in [`site/`](site/). Its content was generated from the v02 DOCX source; the older Markdown file in the repository is not used to build the reader.

## Deploy to Cloudflare Pages

Connect this GitHub repository to Cloudflare Pages with:

- **Framework preset:** None
- **Build command:** leave blank
- **Build output directory:** `site`

The generated HTML, CSS, JavaScript, table of contents, and search index are committed as static files, so Cloudflare does not need Python or a build step.

## Regenerate from the DOCX

Install the builder dependency and pass the v02 DOCX path:

```powershell
python -m pip install -r scripts/requirements.txt
python scripts/build_site.py "C:\path\to\Dolilsoho_Namajer_Masael_extended_edition_v02.docx" --output site
```

Commit the regenerated `site/` output to publish the update.

## Reader features

- Chapter and subsection navigation in a collapsible sidebar
- Full-book search, including Arabic text
- RTL Arabic rendering, with Bangla text and mixed-script passages preserved
- Adjustable text size, light/sepia/dark themes, bookmarks, and reading-position resume
- Responsive layout, keyboard search shortcut, and print styles
