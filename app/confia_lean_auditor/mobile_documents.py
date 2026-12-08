"""Pure composition of existing public documents; no authentication or data access."""
import re

def compose(source, institutional=False):
    html = source.read_text()
    html = html.replace('width=device-width, initial-scale=1"', 'width=device-width, initial-scale=1, viewport-fit=cover"')
    html = html.replace('</head>', '<link rel="stylesheet" href="/mobile/assets/mobile.css">'
        '<script src="/mobile/config.js"></script><script src="/mobile/assets/client.js"></script>'
        '<script src="/mobile/assets/bridge.js"></script></head>')
    html = re.sub(r'<body\b', '<body data-mobile="true"', html, count=1)
    if institutional:
        html = html.replace('<body data-mobile="true">', '<body data-mobile="true" class="auth-enabled auth-loading">')
    return html
