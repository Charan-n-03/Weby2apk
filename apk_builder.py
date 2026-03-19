"""
APK Builder — generates an Android WebView APK from a template project.

Flow:
  1. Copy android_template/ to a temp directory
  2. Inject target URL, app name, package name, icon
  3. Run Gradle build via subprocess
  4. Return path to built APK
"""
import os
import re
import shutil
import subprocess
import tempfile
import logging
import requests
from pathlib import Path
from datetime import datetime, timezone

logger = logging.getLogger(__name__)


class APKBuildError(Exception):
    """Raised when APK build fails."""
    pass


def sanitize_package_name(name: str) -> str:
    """
    Convert a string into a valid Android package name.
    e.g. 'My Cool App!' -> 'my_cool_app'
    """
    # Remove non-alphanumeric chars, replace spaces with underscores
    clean = re.sub(r'[^a-zA-Z0-9\s]', '', name)
    clean = re.sub(r'\s+', '_', clean.strip()).lower()
    # Ensure it starts with a letter
    if clean and not clean[0].isalpha():
        clean = 'app_' + clean
    return clean or 'webapp'


def sanitize_app_name(name: str) -> str:
    """Sanitize app name for use in Android resources."""
    # Remove characters that would break XML
    clean = re.sub(r'[<>&"\']', '', name)
    return clean.strip()[:50] or 'Web App'


def download_icon(icon_url: str, dest_path: str) -> bool:
    """Download a favicon/icon and save to dest_path. Returns True on success."""
    if not icon_url:
        return False
    try:
        resp = requests.get(icon_url, timeout=10, stream=True)
        resp.raise_for_status()
        with open(dest_path, 'wb') as f:
            for chunk in resp.iter_content(8192):
                f.write(chunk)
        return True
    except Exception as e:
        logger.warning(f"Failed to download icon from {icon_url}: {e}")
        return False


def generate_letter_icon(app_name: str, theme_color: str, dest_path: str):
    """Generate a fallback icon using the first letter of the app name."""
    try:
        from PIL import Image, ImageDraw, ImageFont
    except ImportError:
        logger.warning("Pillow not installed, skipping fallback icon generation.")
        return

    letter = app_name[0].upper() if app_name else 'W'
    size = 192
    if not (theme_color and theme_color.startswith('#')):
        theme_color = '#1D9E75'

    img = Image.new('RGBA', (size, size), theme_color)
    draw = ImageDraw.Draw(img)
    
    font = None
    try:
        if os.name == 'nt':
            font = ImageFont.truetype("arial.ttf", 100)
        else:
            font = ImageFont.truetype("sans-serif.ttf", 100)
    except Exception:
        font = ImageFont.load_default()
        
    try:
        bbox = draw.textbbox((0, 0), letter, font=font)
        w = bbox[2] - bbox[0]
        h = bbox[3] - bbox[1]
    except Exception:
        # Fallback for old Pillow versions
        w, h = draw.textsize(letter, font=font)
        
    x = (size - w) / 2
    y = ((size - h) / 2) - 10
    
    draw.text((x, y), letter, font=font, fill="white")
    img.save(dest_path, "PNG")
    logger.info(f"Generated fallback icon at {dest_path}")


def build_apk(
    target_url: str,
    app_name: str,
    package_name: str,
    icon_url: str = '',
    theme_color: str = '#1D9E75',
    android_sdk_path: str = '',
    output_dir: str = './apk_output',
) -> str:
    """
    Build an APK from the Android template project.

    Args:
        target_url: The website URL to wrap in a WebView
        app_name: Display name of the app
        package_name: Android package name (e.g. com.web2apk.myapp)
        icon_url: URL to download app icon from
        theme_color: Hex color for app theme
        android_sdk_path: Path to Android SDK
        output_dir: Where to save the final APK

    Returns:
        Absolute path to the built APK file

    Raises:
        APKBuildError: If the build fails
    """
    app_name = sanitize_app_name(app_name)
    pkg_suffix = sanitize_package_name(app_name)
    full_package = package_name or f'com.web2apk.{pkg_suffix}'

    # Validate package name format
    if not re.match(r'^[a-z][a-z0-9]*(\.[a-z][a-z0-9_]*)+$', full_package):
        full_package = f'com.web2apk.{pkg_suffix}'

    template_dir = Path(__file__).parent / 'android_template'
    if not template_dir.exists():
        raise APKBuildError("Android template project not found.")

    # Create output directory
    output_path = Path(output_dir)
    output_path.mkdir(parents=True, exist_ok=True)

    # Create temp build directory
    build_dir = Path(tempfile.mkdtemp(prefix='web2apk_build_'))
    logger.info(f"Build directory: {build_dir}")

    try:
        # 1. Copy template to temp dir
        project_dir = build_dir / 'project'
        shutil.copytree(str(template_dir), str(project_dir))

        # 2. Inject configuration into template files
        _inject_config(project_dir, target_url, app_name, full_package, theme_color)

        # 3. Download or copy app icon
        icon_dest = project_dir / 'app' / 'src' / 'main' / 'res' / 'drawable' / 'app_icon.png'
        icon_dest.parent.mkdir(parents=True, exist_ok=True)
        
        icon_downloaded = False
        if icon_url:
            if icon_url.startswith('/static/uploads/'):
                local_path = Path(__file__).parent / icon_url.lstrip('/')
                if local_path.exists():
                    shutil.copy2(str(local_path), str(icon_dest))
                    icon_downloaded = True
            else:
                icon_downloaded = download_icon(icon_url, str(icon_dest))
                
        if not icon_downloaded:
            # Fallback format: use valid_color directly
            valid_color = theme_color if (theme_color and str(theme_color).startswith('#')) else '#1D9E75'
            generate_letter_icon(app_name, valid_color, str(icon_dest))

        # 4. Set up local.properties with SDK path
        sdk_path = android_sdk_path or os.environ.get('ANDROID_HOME', '')
        if sdk_path:
            local_props = project_dir / 'local.properties'
            local_props.write_text(f'sdk.dir={sdk_path.replace(chr(92), "/")}\n')

        # 5. Run Gradle build
        gradlew = project_dir / ('gradlew.bat' if os.name == 'nt' else 'gradlew')

        if not os.name == 'nt':
            os.chmod(str(gradlew), 0o755)

        logger.info("Starting Gradle build...")

        env = os.environ.copy()
        if android_sdk_path:
            env['ANDROID_HOME'] = android_sdk_path
            env['ANDROID_SDK_ROOT'] = android_sdk_path

        result = subprocess.run(
            [str(gradlew), 'assembleDebug', '--no-daemon', '--stacktrace'],
            cwd=str(project_dir),
            capture_output=True,
            text=True,
            timeout=300,  # 5 minute timeout
            env=env,
        )

        if result.returncode != 0:
            logger.error(f"Gradle build failed:\n{result.stderr[-3000:]}")
            raise APKBuildError(
                f"Gradle build failed. Check that Android SDK and JDK are properly configured.\n"
                f"STDOUT: {result.stdout}\n"
                f"STDERR: {result.stderr}\n"
            )

        # 6. Find the built APK
        apk_search_dir = project_dir / 'app' / 'build' / 'outputs' / 'apk' / 'debug'
        apk_files = list(apk_search_dir.glob('*.apk')) if apk_search_dir.exists() else []

        if not apk_files:
            raise APKBuildError("Build completed but APK file not found.")

        # 7. Copy APK to output directory with unique name
        timestamp = datetime.now(timezone.utc).strftime('%Y%m%d_%H%M%S')
        safe_name = re.sub(r'[^a-zA-Z0-9]', '_', app_name)[:30]
        final_name = f'{safe_name}_{timestamp}.apk'
        final_path = output_path / final_name

        shutil.copy2(str(apk_files[0]), str(final_path))
        logger.info(f"APK built successfully: {final_path}")

        return str(final_path.resolve())

    except APKBuildError:
        raise
    except subprocess.TimeoutExpired:
        raise APKBuildError("Build timed out after 5 minutes.")
    except Exception as e:
        logger.error(f"Unexpected build error: {e}", exc_info=True)
        raise APKBuildError(f"Build failed: {str(e)}")
    finally:
        # Clean up temp build directory
        try:
            shutil.rmtree(str(build_dir), ignore_errors=True)
        except Exception:
            pass


def _inject_config(project_dir: Path, url: str, app_name: str,
                   package_name: str, theme_color: str):
    """Replace placeholders in the template project files."""
    # Ensure theme color is a valid Android Hex before injecting
    valid_color = theme_color if (theme_color and str(theme_color).startswith('#')) else '#1D9E75'

    replacements = {
        '{{TARGET_URL}}': url,
        '{{APP_NAME}}': app_name,
        '{{PACKAGE_NAME}}': package_name,
        '{{THEME_COLOR}}': valid_color,
    }

    # Files that contain placeholders
    files_to_process = [
        'app/build.gradle',
        'app/src/main/AndroidManifest.xml',
        'app/src/main/java/com/web2apk/template/MainActivity.java',
        'app/src/main/res/values/strings.xml',
        'app/src/main/res/values/colors.xml',
    ]

    for rel_path in files_to_process:
        file_path = project_dir / rel_path
        if not file_path.exists():
            logger.warning(f"Template file not found: {rel_path}")
            continue

        content = file_path.read_text(encoding='utf-8')
        for placeholder, value in replacements.items():
            content = content.replace(placeholder, value)
        file_path.write_text(content, encoding='utf-8')

    # Handle package directory renaming for Java source
    _rename_package_dir(project_dir, package_name)


def _rename_package_dir(project_dir: Path, package_name: str):
    """
    Rename the Java package directory structure to match the target package name.
    Template uses com.web2apk.template — rename to match actual package.
    """
    src_java_dir = project_dir / 'app' / 'src' / 'main' / 'java'
    old_pkg_dir = src_java_dir / 'com' / 'web2apk' / 'template'

    if not old_pkg_dir.exists():
        return

    # Create new package directory
    parts = package_name.split('.')
    new_pkg_dir = src_java_dir
    for part in parts:
        new_pkg_dir = new_pkg_dir / part
    new_pkg_dir.mkdir(parents=True, exist_ok=True)

    # Move Java files
    for java_file in old_pkg_dir.glob('*.java'):
        content = java_file.read_text(encoding='utf-8')
        content = content.replace('package com.web2apk.template;',
                                  f'package {package_name};')
        dest = new_pkg_dir / java_file.name
        dest.write_text(content, encoding='utf-8')

    # Clean up old directory (if different from new)
    if str(old_pkg_dir) != str(new_pkg_dir):
        shutil.rmtree(str(src_java_dir / 'com' / 'web2apk' / 'template'),
                       ignore_errors=True)


def generate_manifest(url: str, name: str, icon_url: str) -> dict:
    """
    Generates a PWA Web App Manifest (alternative to full APK build).
    Useful for PWABuilder workflow.
    """
    return {
        "name": sanitize_app_name(name),
        "short_name": sanitize_app_name(name)[:12],
        "start_url": url,
        "display": "standalone",
        "orientation": "portrait",
        "background_color": "#ffffff",
        "theme_color": "#1D9E75",
        "icons": [
            {
                "src": icon_url,
                "sizes": "192x192",
                "type": "image/png"
            }
        ],
        "related_applications": [],
        "prefer_related_applications": False,
    }
