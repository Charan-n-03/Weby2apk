/**
 * Web2APK — Premium Client-side JavaScript
 */

document.addEventListener('DOMContentLoaded', () => {
    // 1. Mobile Menu Toggle
    const mobileBtn = document.getElementById('mobileMenuBtn');
    const navLinks = document.querySelector('.nav-links');
    if (mobileBtn && navLinks) {
        mobileBtn.addEventListener('click', () => {
            mobileBtn.classList.toggle('active');
            navLinks.classList.toggle('active');
        });
    }

    // 2. Navbar Scroll Effect
    const navbar = document.querySelector('.navbar');
    window.addEventListener('scroll', () => {
        if (window.scrollY > 20) {
            navbar.classList.add('scrolled');
        } else {
            navbar.classList.remove('scrolled');
        }
    });

    // 3. Auto-dismiss flash messages
    document.querySelectorAll('.flash').forEach(flash => {
        setTimeout(() => {
            flash.style.opacity = '0';
            flash.style.transform = 'translateY(-10px)';
            setTimeout(() => flash.remove(), 300);
        }, 5000);
    });

    // 4. Convert Form Loading State
    const convertForm = document.getElementById('convertForm');
    if (convertForm) {
        convertForm.addEventListener('submit', (e) => {
            // Check HTML5 validity first
            if (!convertForm.checkValidity()) return;

            const btn = document.getElementById('convertBtn');
            const btnText = btn.querySelector('.btn-text');
            const btnLoading = btn.querySelector('.btn-loading');

            if (btnText && btnLoading) {
                btnText.style.display = 'none';
                btnLoading.style.display = 'inline-block';
                btn.style.pointerEvents = 'none'; // Prevent double clicks without disabling form submission

                // Add a cool pulse animation state
                btn.style.animation = 'pulse 1.5s infinite';
            }
        });
    }

    // 5. URL Input Formatting
    const urlInput = document.getElementById('url');
    if (urlInput) {
        urlInput.addEventListener('blur', () => {
            let val = urlInput.value.trim();
            if (val && !val.startsWith('http://') && !val.startsWith('https://')) {
                urlInput.value = 'https://' + val;
            }
        });
    }

    // 6. Interactive Mouse Glow (Antigravity Style)
    const glowOverlay = document.querySelector('.mouse-glow-overlay');
    if (glowOverlay) {
        window.addEventListener('mousemove', (e) => {
            const x = e.clientX;
            const y = e.clientY;
            glowOverlay.style.setProperty('--mouse-x', `${x}px`);
            glowOverlay.style.setProperty('--mouse-y', `${y}px`);
        });
    }
});
