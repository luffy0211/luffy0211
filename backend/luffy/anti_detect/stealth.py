"""
反检测脚本集合 — 25 项浏览器指纹 evasion。

移植自 xhs-automation/note/publish/stealth.js，适配 Playwright Python add_init_script API。

用法:
    from luffy.anti_detect.stealth import get_stealth_args, apply_stealth_scripts
    args = get_stealth_args()
    context = await browser.new_context(...)
    await apply_stealth_scripts(context, chrome_version, seed)
"""

import logging

logger = logging.getLogger("anti_detect.stealth")

# ── 启动参数 ──────────────────────────────────────────────────────────────────

def get_stealth_args() -> list[str]:
    return [
        "--disable-blink-features=AutomationControlled",
        "--disable-dev-shm-usage",
        "--disable-infobars",
        "--no-first-run",
        "--no-default-browser-check",
        "--disable-extensions",
        "--disable-component-extensions-with-background-pages",
        "--webrtc-ip-handling-policy=disable_non_proxied_udp",
        "--start-maximized",
        "--no-sandbox",
        "--disable-setuid-sandbox",
    ]


# ── 核心: 注入所有 stealth 脚本 ──────────────────────────────────────────────

async def apply_stealth_scripts(context, chrome_version: str = "136.0.7103.93", seed: str = None, browser: str = "chrome"):
    """
    将所有 25 项 stealth evasion 注入到 BrowserContext。
    注意: 必须在创建任何 page 之前调用。

    Args:
        context: Playwright BrowserContext
        chrome_version: Chrome/Edge 版本号
        seed: 指纹种子（仅 headless Chrome 需要，Edge 传 None）
        browser: "chrome" 或 "edge"
    """
    try:
        from luffy.anti_detect.fingerprint import build_user_agent_data
    except ImportError:
        from anti_detect.fingerprint import build_user_agent_data

    ua_data = build_user_agent_data(chrome_version, browser=browser)

    # ── 0. Function.prototype.toString 保护 ───────────────────────────────────
    await context.add_init_script("""
        const _nativeToString = Function.prototype.toString;
        const _nativeToStringStr = 'function toString() { [native code] }';
        const _nativeFnMap = new WeakMap();
        window.__makeNative = function(fn, nativeName) {
            _nativeFnMap.set(fn, `function ${nativeName || fn.name || ''}() { [native code] }`);
        };
        Function.prototype.toString = function() {
            if (_nativeFnMap.has(this)) return _nativeFnMap.get(this);
            return _nativeToString.call(this);
        };
        _nativeFnMap.set(Function.prototype.toString, _nativeToStringStr);
    """)

    # ── 1. navigator.webdriver ────────────────────────────────────────────────
    await context.add_init_script("""
        if (navigator.webdriver !== false) {
            Object.defineProperty(Navigator.prototype, 'webdriver', {
                get: () => false,
                configurable: true,
            });
        }
    """)

    # ── 2. window.chrome ──────────────────────────────────────────────────────
    await context.add_init_script("""
        if (!window.chrome) {
            Object.defineProperty(window, 'chrome', {
                writable: true, enumerable: true, configurable: false, value: {},
            });
        }
        if (!('app' in window.chrome)) {
            window.chrome.app = {
                isInstalled: false,
                InstallState: { DISABLED: 'disabled', INSTALLED: 'installed', NOT_INSTALLED: 'not_installed' },
                RunningState: { CANNOT_RUN: 'cannot_run', READY_TO_RUN: 'ready_to_run', RUNNING: 'running' },
                get isInstalled() { return false; },
                getDetails: function getDetails() { return null; },
                getIsInstalled: function getIsInstalled() { return false; },
                runningState: function runningState() { return 'cannot_run'; },
            };
        }
        if (!('csi' in window.chrome)) {
            let _csiCache = null;
            window.chrome.csi = function() {
                if (!_csiCache) {
                    const now = Date.now();
                    _csiCache = {
                        startE: now, onloadT: now + Math.floor(Math.random() * 300),
                        pageT: Math.random() * 1000 + 500, tran: 15,
                    };
                }
                return _csiCache;
            };
        }
        if (!('loadTimes' in window.chrome)) {
            let _loadTimesCache = null;
            window.chrome.loadTimes = function() {
                if (!_loadTimesCache) {
                    const timing = performance.timing || {};
                    const navStart = (timing.navigationStart || Date.now()) / 1000;
                    const loadOffset = Math.random() * 2 + 0.5;
                    _loadTimesCache = Object.freeze({
                        commitLoadTime: navStart + 0.1 + Math.random() * 0.3,
                        connectionInfo: 'h2',
                        finishDocumentLoadTime: navStart + loadOffset * 0.8,
                        finishLoadTime: navStart + loadOffset,
                        firstPaintAfterLoadTime: 0,
                        firstPaintTime: navStart + 0.2 + Math.random() * 0.5,
                        navigationType: 'Other',
                        npnNegotiatedProtocol: 'h2',
                        requestTime: navStart,
                        startLoadTime: navStart + 0.05,
                        wasAlternateProtocolAvailable: false,
                        wasFetchedViaSpdy: true,
                        wasNpnNegotiated: true,
                    });
                }
                return _loadTimesCache;
            };
        }
        if (!('runtime' in window.chrome)) {
            const isSecure = window.location.protocol.startsWith('https');
            if (isSecure) {
                window.chrome.runtime = {
                    OnInstalledReason: { CHROME_UPDATE: 'chrome_update', INSTALL: 'install', SHARED_MODULE_UPDATE: 'shared_module_update', UPDATE: 'update' },
                    OnRestartRequiredReason: { APP_UPDATE: 'app_update', OS_UPDATE: 'os_update', PERIODIC: 'periodic' },
                    PlatformArch: { ARM: 'arm', ARM64: 'arm64', MIPS: 'mips', MIPS64: 'mips64', X86_32: 'x86-32', X86_64: 'x86-64' },
                    PlatformNaclArch: { ARM: 'arm', MIPS: 'mips', MIPS64: 'mips64', X86_32: 'x86-32', X86_64: 'x86-64' },
                    PlatformOs: { ANDROID: 'android', CROS: 'cros', LINUX: 'linux', MAC: 'mac', OPENBSD: 'openbsd', WIN: 'win' },
                    RequestUpdateCheckStatus: { NO_UPDATE: 'no_update', THROTTLED: 'throttled', UPDATE_AVAILABLE: 'update_available' },
                    get id() { return undefined; },
                    connect: undefined,
                    sendMessage: undefined,
                };
            }
        }
    """)

    # ── 3. navigator.plugins / mimeTypes ──────────────────────────────────────
    await context.add_init_script("""
        const hasPlugins = navigator.plugins && navigator.plugins.length > 0;
        if (!hasPlugins) {
            const pluginData = [
                { name: 'PDF Viewer', filename: 'internal-pdf-viewer', description: 'Portable Document Format', mimeTypes: [{ type: 'application/pdf', suffixes: 'pdf', description: 'Portable Document Format' }] },
                { name: 'Chrome PDF Viewer', filename: 'internal-pdf-viewer', description: '', mimeTypes: [{ type: 'application/pdf', suffixes: 'pdf', description: '' }] },
                { name: 'Chromium PDF Viewer', filename: 'internal-pdf-viewer', description: '', mimeTypes: [{ type: 'application/pdf', suffixes: 'pdf', description: '' }] },
                { name: 'Microsoft Edge PDF Viewer', filename: 'internal-pdf-viewer', description: '', mimeTypes: [{ type: 'application/pdf', suffixes: 'pdf', description: '' }] },
                { name: 'WebKit built-in PDF', filename: 'internal-pdf-viewer', description: '', mimeTypes: [{ type: 'application/pdf', suffixes: 'pdf', description: '' }] },
            ];
            const fakePluginArray = Object.create(PluginArray.prototype);
            const fakePlugins = [];
            for (let i = 0; i < pluginData.length; i++) {
                const pd = pluginData[i];
                const plugin = Object.create(Plugin.prototype);
                Object.defineProperties(plugin, {
                    name: { value: pd.name, enumerable: true },
                    filename: { value: pd.filename, enumerable: true },
                    description: { value: pd.description, enumerable: true },
                    length: { value: pd.mimeTypes.length, enumerable: true },
                });
                fakePlugins.push(plugin);
            }
            Object.defineProperty(fakePluginArray, 'length', { value: fakePlugins.length });
            for (let i = 0; i < fakePlugins.length; i++) {
                Object.defineProperty(fakePluginArray, i, { value: fakePlugins[i], enumerable: true });
                Object.defineProperty(fakePluginArray, fakePlugins[i].name, { value: fakePlugins[i] });
            }
            fakePluginArray.item = function(index) { return this[index] || null; };
            fakePluginArray.namedItem = function(name) { return this[name] || null; };
            fakePluginArray.refresh = function() {};
            Object.defineProperty(Object.getPrototypeOf(navigator), 'plugins', { get: () => fakePluginArray });
        }
    """)

    # ── 4. WebGL vendor/renderer ──────────────────────────────────────────────
    await context.add_init_script("""
        const SWIFTSHADER_PATTERNS = ['swiftshader', 'llvmpipe', 'softpipe', 'software'];
        function patchWebGL(proto) {
            if (!proto) return;
            const origGetParameter = proto.getParameter;
            proto.getParameter = function(param) {
                const val = origGetParameter.call(this, param);
                if (param === 37446 && typeof val === 'string') {
                    const lower = val.toLowerCase();
                    if (SWIFTSHADER_PATTERNS.some(p => lower.includes(p))) {
                        return 'ANGLE (NVIDIA, NVIDIA GeForce RTX 3060 Direct3D11 vs_5_0 ps_5_0, D3D11)';
                    }
                }
                if (param === 37445 && typeof val === 'string') {
                    const lower = val.toLowerCase();
                    if (SWIFTSHADER_PATTERNS.some(p => lower.includes(p)) || lower === 'google inc.') {
                        return 'Google Inc. (NVIDIA)';
                    }
                }
                return val;
            };
            if (window.__makeNative) window.__makeNative(proto.getParameter, 'getParameter');
        }
        patchWebGL(WebGLRenderingContext.prototype);
        if (typeof WebGL2RenderingContext !== 'undefined') patchWebGL(WebGL2RenderingContext.prototype);
    """)

    # ── 5. window.outerWidth / outerHeight ────────────────────────────────────
    await context.add_init_script("""
        try {
            if (window.outerWidth && window.outerHeight) return;
            const windowFrame = 85;
            window.outerWidth = window.innerWidth;
            window.outerHeight = window.innerHeight + windowFrame;
        } catch (err) {}
    """)

    # ── 6. media codecs ───────────────────────────────────────────────────────
    await context.add_init_script("""
        const originalCanPlayType = HTMLMediaElement.prototype.canPlayType;
        HTMLMediaElement.prototype.canPlayType = function(type) {
            if (!type) return originalCanPlayType.call(this, type);
            const trimmed = type.trim().split(';')[0];
            if (trimmed === 'video/mp4' && type.includes('avc1.42E01E')) return 'probably';
            if (trimmed === 'audio/x-m4a' && !type.includes('codecs=')) return 'maybe';
            if (trimmed === 'audio/aac' && !type.includes('codecs=')) return 'probably';
            return originalCanPlayType.call(this, type);
        };
        if (window.__makeNative) window.__makeNative(HTMLMediaElement.prototype.canPlayType, 'canPlayType');
    """)

    # ── 7. Notification.permission ────────────────────────────────────────────
    await context.add_init_script("""
        const isSecure = document.location.protocol.startsWith('https');
        if (isSecure) {
            Object.defineProperty(Notification, 'permission', {
                get: () => 'default', configurable: true,
            });
        }
    """)

    # ── 8. navigator.languages ────────────────────────────────────────────────
    await context.add_init_script("""
        Object.defineProperty(Object.getPrototypeOf(navigator), 'languages', {
            get: () => Object.freeze(['zh-CN', 'zh', 'en-US', 'en']),
            configurable: true,
        });
    """)

    # ── 9. navigator.vendor ───────────────────────────────────────────────────
    await context.add_init_script("""
        Object.defineProperty(Object.getPrototypeOf(navigator), 'vendor', {
            get: () => 'Google Inc.', configurable: true,
        });
    """)

    # ── 10. navigator.platform ────────────────────────────────────────────────
    await context.add_init_script("""
        Object.defineProperty(Object.getPrototypeOf(navigator), 'platform', {
            get: () => 'Win32', configurable: true,
        });
    """)

    # ── 11. navigator.hardwareConcurrency ─────────────────────────────────────
    await context.add_init_script("""
        Object.defineProperty(Object.getPrototypeOf(navigator), 'hardwareConcurrency', {
            get: () => 8, configurable: true,
        });
    """)

    # ── 12. navigator.deviceMemory ────────────────────────────────────────────
    await context.add_init_script("""
        Object.defineProperty(Object.getPrototypeOf(navigator), 'deviceMemory', {
            get: () => 8, configurable: true,
        });
    """)

    # ── 15. Playwright 特征清理 ───────────────────────────────────────────────
    await context.add_init_script("""
        const PW_PATTERN = /^(__playwright|__pw|__PW)/;
        const _origGetOwnPropertyNames = Object.getOwnPropertyNames;
        Object.getOwnPropertyNames = function(obj) {
            const names = _origGetOwnPropertyNames.call(this, obj);
            if (obj === window || obj === globalThis) return names.filter(n => !PW_PATTERN.test(n));
            return names;
        };
        if (window.__makeNative) window.__makeNative(Object.getOwnPropertyNames, 'getOwnPropertyNames');

        const _origKeys = Object.keys;
        Object.keys = function(obj) {
            const keys = _origKeys.call(this, obj);
            if (obj === window || obj === globalThis) return keys.filter(k => !PW_PATTERN.test(k));
            return keys;
        };
        if (window.__makeNative) window.__makeNative(Object.keys, 'keys');

        const _origGetOwnPropertyDescriptors = Object.getOwnPropertyDescriptors;
        Object.getOwnPropertyDescriptors = function(obj) {
            const descs = _origGetOwnPropertyDescriptors.call(this, obj);
            if (obj === window || obj === globalThis) {
                for (const key of _origGetOwnPropertyNames.call(Object, descs)) {
                    if (PW_PATTERN.test(key)) delete descs[key];
                }
            }
            return descs;
        };
        if (window.__makeNative) window.__makeNative(Object.getOwnPropertyDescriptors, 'getOwnPropertyDescriptors');

        for (const key of _origGetOwnPropertyNames.call(Object, window)) {
            if (PW_PATTERN.test(key)) { try { delete window[key]; } catch {} }
        }
    """)

    # ── 16. Error stack 清理 ──────────────────────────────────────────────────
    await context.add_init_script("""
        const origPrepareStackTrace = Error.prepareStackTrace;
        Error.prepareStackTrace = function(error, structuredStackTrace) {
            if (origPrepareStackTrace) {
                const result = origPrepareStackTrace(error, structuredStackTrace);
                if (typeof result === 'string') {
                    return result.replace(/__puppeteer_evaluation_script__/g, '')
                        .replace(/pptr:/g, '').replace(/UtilityScript\\./g, '');
                }
                return result;
            }
            return undefined;
        };
    """)

    # ── 18. navigator.userAgentData ───────────────────────────────────────────
    import json
    _ua_data_json = json.dumps(ua_data)
    await context.add_init_script(f"""
        const uaData = JSON.parse('{_ua_data_json}');
        const uaDataObj = {{
            brands: uaData.brands,
            mobile: false,
            platform: 'Windows',
            getHighEntropyValues: (hints) => Promise.resolve(uaData.highEntropy),
            toJSON() {{ return {{ brands: uaData.brands, mobile: false, platform: 'Windows' }}; }},
        }};
        Object.defineProperty(Navigator.prototype, 'userAgentData', {{
            get: () => uaDataObj, configurable: true, enumerable: true,
        }});
    """)

    # ── 19. navigator.connection ──────────────────────────────────────────────
    await context.add_init_script("""
        if (!navigator.connection) {
            const connectionInfo = {
                effectiveType: '4g', downlink: 10, rtt: 50, saveData: false, type: 'unknown',
                addEventListener: function() {}, removeEventListener: function() {},
                dispatchEvent: function() { return true; },
            };
            Object.defineProperty(Navigator.prototype, 'connection', {
                get: () => connectionInfo, configurable: true, enumerable: true,
            });
        }
    """)

    # ── 20. WebRTC IP 泄露防护 ────────────────────────────────────────────────
    await context.add_init_script("""
        if (typeof window.RTCPeerConnection !== 'undefined') {
            const OrigRTC = window.RTCPeerConnection;
            const privateIpPattern = /(?:^10\\.|^172\\.(?:1[6-9]|2\\d|3[01])\\.|^192\\.168\\.)/;
            window.RTCPeerConnection = function(...args) {
                const pc = new OrigRTC(...args);
                const origAddEvent = pc.addEventListener.bind(pc);
                pc.addEventListener = function(type, listener, ...rest) {
                    if (type === 'icecandidate') {
                        const wrapped = (event) => {
                            if (event.candidate && event.candidate.candidate) {
                                const parts = event.candidate.candidate.split(' ');
                                const ip = parts[4];
                                if (ip && privateIpPattern.test(ip)) return;
                            }
                            listener(event);
                        };
                        return origAddEvent(type, wrapped, ...rest);
                    }
                    return origAddEvent(type, listener, ...rest);
                };
                let _onicecandidateHandler = null;
                Object.defineProperty(pc, 'onicecandidate', {
                    get: () => _onicecandidateHandler,
                    set: (handler) => {
                        _onicecandidateHandler = handler;
                        pc.addEventListener('icecandidate', (event) => {
                            if (typeof handler === 'function') handler(event);
                        });
                    },
                    configurable: true,
                });
                return pc;
            };
            window.RTCPeerConnection.prototype = OrigRTC.prototype;
            Object.setPrototypeOf(window.RTCPeerConnection, OrigRTC);
            if (window.__makeNative) window.__makeNative(window.RTCPeerConnection, 'RTCPeerConnection');
        }
    """)

    # ── 22. navigator.pdfViewerEnabled ────────────────────────────────────────
    await context.add_init_script("""
        if (!('pdfViewerEnabled' in navigator)) {
            Object.defineProperty(Navigator.prototype, 'pdfViewerEnabled', {
                get: () => true, configurable: true, enumerable: true,
            });
        }
    """)

    # ── 23. navigator.maxTouchPoints ──────────────────────────────────────────
    await context.add_init_script("""
        Object.defineProperty(Navigator.prototype, 'maxTouchPoints', {
            get: () => 0, configurable: true,
        });
    """)

    # ── 24. screen 属性兜底 ──────────────────────────────────────────────────
    await context.add_init_script("""
        const vw = window.innerWidth || 1440;
        const vh = window.innerHeight || 900;
        if (!screen.width || screen.width < vw) {
            Object.defineProperty(screen, 'width', { get: () => 1920 });
            Object.defineProperty(screen, 'height', { get: () => 1080 });
            Object.defineProperty(screen, 'availWidth', { get: () => 1920 });
            Object.defineProperty(screen, 'availHeight', { get: () => 1040 });
            Object.defineProperty(screen, 'colorDepth', { get: () => 24 });
            Object.defineProperty(screen, 'pixelDepth', { get: () => 24 });
        }
    """)

    # ── 25. Canvas / Audio 指纹防护 ───────────────────────────────────────────
    if seed:
        try:
            from luffy.anti_detect.canvas_defense import apply_fingerprint_defense
        except ImportError:
            from anti_detect.canvas_defense import apply_fingerprint_defense
        await apply_fingerprint_defense(context, seed)

    browser_name = "Edge" if browser == "edge" else "Chrome"
    logger.info(f"[Stealth] 已注入 25 项反检测脚本 ({browser_name} {chrome_version})")
