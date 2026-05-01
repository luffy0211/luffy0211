"""
Canvas & Audio 指纹噪声注入。

使用基于种子的确定性 xorshift128 PRNG 对 Canvas 和 Audio 指纹注入微量噪声。
同一账号（相同 seed）跨会话指纹一致；不同账号指纹不同。
移植自 xhs-automation/note/publish/canvas-audio-defense.js。
"""

import logging

logger = logging.getLogger("anti_detect.canvas_defense")


async def apply_fingerprint_defense(context, seed: str):
    """注入 Canvas 和 Audio 指纹防护。"""
    await _apply_canvas_defense(context, seed)
    await _apply_audio_defense(context, seed)


async def _apply_canvas_defense(context, seed: str):
    await context.add_init_script(f"""
        (function() {{
            const seedStr = '{seed}';

            function createPRNG(seed) {{
                let s0 = 0, s1 = 0, s2 = 0, s3 = 0;
                for (let i = 0; i < seed.length; i++) {{
                    const idx = i % 4;
                    const charCode = seed.charCodeAt(i);
                    if (idx === 0) s0 = (s0 + charCode) | 0;
                    else if (idx === 1) s1 = (s1 + charCode) | 0;
                    else if (idx === 2) s2 = (s2 + charCode) | 0;
                    else s3 = (s3 + charCode) | 0;
                }}
                if ((s0 | s1 | s2 | s3) === 0) s0 = 1;
                return function() {{
                    const t = s0 ^ (s0 << 11);
                    s0 = s1; s1 = s2; s2 = s3;
                    s3 = (s3 ^ (s3 >>> 19)) ^ (t ^ (t >>> 8));
                    return (s3 >>> 0) / 4294967296;
                }};
            }}

            const rng = createPRNG(seedStr);
            const _canvasNoised = new WeakSet();
            const _makeNative = window.__makeNative || function() {{}};

            function addCanvasNoise(canvas) {{
                if (!canvas || canvas.width === 0 || canvas.height === 0) return;
                if (_canvasNoised.has(canvas)) return;
                let ctx;
                try {{ ctx = canvas.getContext('2d'); }} catch {{ return; }}
                if (!ctx) return;
                try {{
                    const imageData = ctx.getImageData(0, 0, canvas.width, canvas.height);
                    const data = imageData.data;
                    for (let i = 0; i < data.length; i += 4) {{
                        if (rng() < 0.143) {{
                            const delta = rng() < 0.5 ? -1 : 1;
                            data[i] = Math.max(0, Math.min(255, data[i] + delta));
                        }}
                    }}
                    ctx.putImageData(imageData, 0, 0);
                    _canvasNoised.add(canvas);
                }} catch {{}}
            }}

            // Proxy toDataURL
            const origToDataURL = HTMLCanvasElement.prototype.toDataURL;
            HTMLCanvasElement.prototype.toDataURL = function(...args) {{
                addCanvasNoise(this);
                return origToDataURL.apply(this, args);
            }};
            _makeNative(HTMLCanvasElement.prototype.toDataURL, 'toDataURL');

            // Proxy toBlob
            const origToBlob = HTMLCanvasElement.prototype.toBlob;
            HTMLCanvasElement.prototype.toBlob = function(callback, ...args) {{
                addCanvasNoise(this);
                return origToBlob.call(this, callback, ...args);
            }};
            _makeNative(HTMLCanvasElement.prototype.toBlob, 'toBlob');

            // Proxy getImageData
            const origGetImageData = CanvasRenderingContext2D.prototype.getImageData;
            CanvasRenderingContext2D.prototype.getImageData = function(...args) {{
                const result = origGetImageData.apply(this, args);
                if (_canvasNoised.has(this.canvas)) return result;
                const data = result.data;
                for (let i = 0; i < data.length; i += 4) {{
                    if (rng() < 0.143) {{
                        const delta = rng() < 0.5 ? -1 : 1;
                        data[i] = Math.max(0, Math.min(255, data[i] + delta));
                    }}
                }}
                _canvasNoised.add(this.canvas);
                return result;
            }};
            _makeNative(CanvasRenderingContext2D.prototype.getImageData, 'getImageData');

            // Proxy WebGL readPixels
            function patchWebGLReadPixels(proto) {{
                if (!proto) return;
                const origReadPixels = proto.readPixels;
                if (!origReadPixels) return;
                proto.readPixels = function(...args) {{
                    origReadPixels.apply(this, args);
                    const pixels = args[args.length - 1];
                    if (pixels && pixels.length) {{
                        for (let i = 0; i < pixels.length; i += 4) {{
                            if (rng() < 0.143) {{
                                const delta = rng() < 0.5 ? -1 : 1;
                                pixels[i] = Math.max(0, Math.min(255, pixels[i] + delta));
                            }}
                        }}
                    }}
                }};
                _makeNative(proto.readPixels, 'readPixels');
            }}
            patchWebGLReadPixels(WebGLRenderingContext.prototype);
            if (typeof WebGL2RenderingContext !== 'undefined') patchWebGLReadPixels(WebGL2RenderingContext.prototype);
        }})();
    """)


async def _apply_audio_defense(context, seed: str):
    await context.add_init_script(f"""
        (function() {{
            const seedStr = '{seed}';

            function createPRNG(seed) {{
                let s0 = 0, s1 = 0, s2 = 0, s3 = 0;
                const reversed = seed.split('').reverse().join('');
                for (let i = 0; i < reversed.length; i++) {{
                    const idx = i % 4;
                    const charCode = reversed.charCodeAt(i);
                    if (idx === 0) s0 = (s0 + charCode) | 0;
                    else if (idx === 1) s1 = (s1 + charCode) | 0;
                    else if (idx === 2) s2 = (s2 + charCode) | 0;
                    else s3 = (s3 + charCode) | 0;
                }}
                if ((s0 | s1 | s2 | s3) === 0) s0 = 1;
                return function() {{
                    const t = s0 ^ (s0 << 11);
                    s0 = s1; s1 = s2; s2 = s3;
                    s3 = (s3 ^ (s3 >>> 19)) ^ (t ^ (t >>> 8));
                    return (s3 >>> 0) / 4294967296;
                }};
            }}

            const rng = createPRNG(seedStr);
            const _makeNative = window.__makeNative || function() {{}};

            if (typeof OfflineAudioContext !== 'undefined') {{
                const origStartRendering = OfflineAudioContext.prototype.startRendering;
                OfflineAudioContext.prototype.startRendering = function() {{
                    return origStartRendering.call(this).then((audioBuffer) => {{
                        for (let ch = 0; ch < audioBuffer.numberOfChannels; ch++) {{
                            const data = audioBuffer.getChannelData(ch);
                            for (let i = 0; i < data.length; i += 100) {{
                                data[i] += (rng() - 0.5) * 2e-7;
                            }}
                        }}
                        return audioBuffer;
                    }});
                }};
                _makeNative(OfflineAudioContext.prototype.startRendering, 'startRendering');
            }}

            if (typeof AudioContext !== 'undefined') {{
                const origCreateOscillator = AudioContext.prototype.createOscillator;
                AudioContext.prototype.createOscillator = function() {{
                    const osc = origCreateOscillator.call(this);
                    try {{ osc.detune.value = (rng() - 0.5) * 0.04; }} catch {{}}
                    return osc;
                }};
                _makeNative(AudioContext.prototype.createOscillator, 'createOscillator');

                const origCreateDynamicsCompressor = AudioContext.prototype.createDynamicsCompressor;
                AudioContext.prototype.createDynamicsCompressor = function() {{
                    const comp = origCreateDynamicsCompressor.call(this);
                    try {{ comp.knee.value = 30 + (rng() - 0.5) * 0.001; }} catch {{}}
                    return comp;
                }};
                _makeNative(AudioContext.prototype.createDynamicsCompressor, 'createDynamicsCompressor');
            }}
        }})();
    """)
