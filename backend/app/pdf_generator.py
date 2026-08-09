import os
import uuid
from playwright.sync_api import sync_playwright

def generate_pdf_from_content(translated_content, target_language, job_id, output_dir="outputs"):
    # Create HTML
    is_rtl = target_language == "fa"
    dir_attr = "rtl" if is_rtl else "ltr"
    font_family = "'Vazirmatn', sans-serif" if is_rtl else "'Inter', sans-serif"

    html_content = f"""
    <!DOCTYPE html>
    <html lang="{target_language}" dir="{dir_attr}">
    <head>
        <meta charset="UTF-8">
        <title>Translated Book</title>
        <link href="https://fonts.googleapis.com/css2?family=Vazirmatn:wght@400;700&family=Inter:wght@400;700&display=swap" rel="stylesheet">
        <style>
            body {{
                font-family: {font_family};
                line-height: 1.6;
                padding: 2cm;
                color: #1a1a1a;
            }}
            .page {{
                page-break-after: always;
                margin-bottom: 2cm;
            }}
            .text-content {{
                white-space: pre-wrap;
                margin-bottom: 1rem;
                font-size: 14pt;
            }}
            .images {{
                display: flex;
                flex-wrap: wrap;
                gap: 10px;
                justify-content: center;
                margin-top: 1rem;
            }}
            .images img {{
                max-width: 100%;
                height: auto;
                max-height: 400px;
                border-radius: 4px;
            }}
        </style>
    </head>
    <body>
    """

    for page in translated_content:
        html_content += f'<div class="page">'
        html_content += f'<div class="text-content">{page["text"]}</div>'

        if page["images"]:
            html_content += '<div class="images">'
            for img in page["images"]:
                src = f"data:image/{img['ext']};base64,{img['data']}"
                html_content += f'<img src="{src}" alt="extracted image" />'
            html_content += '</div>'

        html_content += f'</div>'

    html_content += """
    </body>
    </html>
    """

    temp_html_path = f"/tmp/{job_id}.html"
    output_pdf_path = os.path.join(output_dir, f"{job_id}.pdf")

    with open(temp_html_path, "w", encoding="utf-8") as f:
        f.write(html_content)

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        page = browser.new_page()
        page.goto(f"file://{temp_html_path}")
        # Wait for fonts to load
        page.evaluate("document.fonts.ready")
        page.pdf(path=output_pdf_path, format="A4", print_background=True)
        browser.close()

    if os.path.exists(temp_html_path):
        os.remove(temp_html_path)

    return output_pdf_path
