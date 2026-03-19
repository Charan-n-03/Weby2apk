"""
Website scraping engine — extracts title, favicon, navigation, images,
and theme color from any URL using BeautifulSoup4.
"""
import re
import requests
from bs4 import BeautifulSoup
from urllib.parse import urljoin, urlparse
import bleach
import logging

logger = logging.getLogger(__name__)

# Mobile user-agent for realistic scraping
MOBILE_UA = (
    'Mozilla/5.0 (Linux; Android 13; Pixel 7) '
    'AppleWebKit/537.36 (KHTML, like Gecko) '
    'Chrome/120.0.6099.230 Mobile Safari/537.36'
)

DESKTOP_UA = (
    'Mozilla/5.0 (Windows NT 10.0; Win64; x64) '
    'AppleWebKit/537.36 (KHTML, like Gecko) '
    'Chrome/120.0.6099.230 Safari/537.36'
)

# Allowed URL schemes
ALLOWED_SCHEMES = {'http', 'https'}

# Request timeout
REQUEST_TIMEOUT = 15


def validate_url(url: str) -> str:
    """
    Validate and sanitize a URL. Returns cleaned URL or raises ValueError.
    """
    url = url.strip()
    if not url:
        raise ValueError("URL cannot be empty.")

    # Auto-prepend https if no scheme
    if not url.startswith(('http://', 'https://')):
        url = 'https://' + url

    parsed = urlparse(url)

    if parsed.scheme not in ALLOWED_SCHEMES:
        raise ValueError(f"Invalid URL scheme: {parsed.scheme}")

    if not parsed.netloc:
        raise ValueError("Invalid URL: no domain found.")

    # Block private/internal IPs (basic SSRF protection)
    hostname = parsed.hostname or ''
    if hostname in ('localhost', '127.0.0.1', '0.0.0.0', '::1'):
        raise ValueError("Cannot convert localhost URLs.")
    if hostname.startswith(('10.', '172.', '192.168.')):
        raise ValueError("Cannot convert private network URLs.")

    return url


def fetch_and_transform(url: str) -> dict:
    """
    Fetch a URL and extract mobile-relevant data.

    Returns dict with: title, favicon, links, images, theme_color, raw_url, error
    """
    url = validate_url(url)

    headers = {'User-Agent': MOBILE_UA}
    try:
        response = requests.get(url, headers=headers, timeout=REQUEST_TIMEOUT,
                                allow_redirects=True, verify=True)
        response.raise_for_status()
    except requests.exceptions.Timeout:
        return _error_result(url, "Request timed out. The website took too long to respond.")
    except requests.exceptions.SSLError:
        return _error_result(url, "SSL certificate error. The website may not support HTTPS.")
    except requests.exceptions.ConnectionError:
        return _error_result(url, "Could not connect to the website. Check the URL and try again.")
    except requests.exceptions.HTTPError as e:
        return _error_result(url, f"HTTP error {e.response.status_code}: {e.response.reason}")
    except Exception as e:
        logger.error(f"Fetch error for {url}: {e}")
        return _error_result(url, f"Failed to fetch website: {str(e)}")

    try:
        soup = BeautifulSoup(response.text, 'lxml')
    except Exception:
        soup = BeautifulSoup(response.text, 'html.parser')

    return {
        'title': _get_title(soup, url),
        'favicon': _get_favicon(soup, url),
        'links': _extract_nav(soup, url),
        'images': _extract_images(soup, url),
        'theme_color': _get_theme_color(soup),
        'description': _get_description(soup),
        'raw_url': url,
        'error': None,
    }


def _error_result(url: str, message: str) -> dict:
    """Return a standardized error result."""
    return {
        'title': url,
        'favicon': '',
        'links': [],
        'images': [],
        'theme_color': '#1D9E75',
        'description': '',
        'raw_url': url,
        'error': message,
    }


def _get_title(soup: BeautifulSoup, url: str) -> str:
    """Extract page title from <title> or og:title."""
    if soup.title and soup.title.string:
        return bleach.clean(soup.title.string.strip())[:255]

    og = soup.find('meta', property='og:title')
    if og and og.get('content'):
        return bleach.clean(og['content'].strip())[:255]

    # Fallback to domain name
    parsed = urlparse(url)
    return parsed.netloc


def _get_favicon(soup: BeautifulSoup, base_url: str) -> str:
    """Extract favicon URL."""
    # Try standard link tags
    for rel in [['icon'], ['shortcut', 'icon'], ['apple-touch-icon']]:
        icon = soup.find('link', rel=rel)
        if icon and icon.get('href'):
            return urljoin(base_url, icon['href'])

    # Try any link with 'icon' in rel
    icon = soup.find('link', rel=lambda r: r and 'icon' in str(r).lower())
    if icon and icon.get('href'):
        return urljoin(base_url, icon['href'])

    # Fallback: /favicon.ico
    return urljoin(base_url, '/favicon.ico')


def _get_theme_color(soup: BeautifulSoup) -> str:
    """Extract theme color from meta tags."""
    meta = soup.find('meta', attrs={'name': 'theme-color'})
    if meta and meta.get('content'):
        color = meta['content'].strip()
        if re.match(r'^#[0-9a-fA-F]{3,8}$', color):
            return color

    meta = soup.find('meta', attrs={'name': 'msapplication-TileColor'})
    if meta and meta.get('content'):
        color = meta['content'].strip()
        if re.match(r'^#[0-9a-fA-F]{3,8}$', color):
            return color

    return '#1D9E75'


def _get_description(soup: BeautifulSoup) -> str:
    """Extract page description."""
    meta = soup.find('meta', attrs={'name': 'description'})
    if meta and meta.get('content'):
        return bleach.clean(meta['content'].strip())[:500]

    og = soup.find('meta', property='og:description')
    if og and og.get('content'):
        return bleach.clean(og['content'].strip())[:500]

    return ''


def _extract_nav(soup: BeautifulSoup, base_url: str) -> list:
    """Extract navigation links (up to 10)."""
    links = []
    seen_texts = set()

    # Try <nav> first
    nav = soup.find('nav')
    container = nav if nav else soup.find('header')

    if container:
        for a in container.find_all('a', href=True):
            text = a.get_text(strip=True)
            if text and text.lower() not in seen_texts and len(text) < 50:
                href = urljoin(base_url, a['href'])
                links.append({
                    'text': bleach.clean(text),
                    'href': href,
                })
                seen_texts.add(text.lower())
                if len(links) >= 10:
                    break

    return links


def _extract_images(soup: BeautifulSoup, base_url: str) -> list:
    """Extract image URLs (up to 8)."""
    images = []
    seen = set()

    for img in soup.find_all('img', src=True):
        src = img.get('src', '').strip()
        if not src or src.startswith('data:'):
            continue

        full_url = urljoin(base_url, src)
        if full_url not in seen:
            images.append(full_url)
            seen.add(full_url)
            if len(images) >= 8:
                break

    return images
