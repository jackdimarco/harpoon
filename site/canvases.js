(() => {
    "use strict";

    const { PI, sin, cos, min, max, exp } = Math;
    const ink = "#0B0A0B";
    const night = "#100205";
    const shadow = "#220308";
    const garnet = "#4B0611";
    const blood = "#7C0F20";
    const ruby = "#9E1429";
    const wine = "#5C0816";
    const deep = "#42050F";
    const scarlet = "#B81D33";
    const slate = "#6B6466";
    const charcoal = "#2D292A";
    const gray = "#988E84";
    const bone = "#EDE4D2";
    const paper = "#F6F5F2";
    const motion = matchMedia("(prefers-reduced-motion: reduce)");
    const stacked = matchMedia("(max-width: 735px)");

    function gradient(g, colors) {
        colors.forEach((color, i) => g.addColorStop(i / (colors.length - 1), color));
        return g;
    }

    function vertical(c, y, end, ...colors) {
        return gradient(c.createLinearGradient(0, y, 0, end), colors);
    }

    function horizontal(c, x, end, ...colors) {
        return gradient(c.createLinearGradient(x, 0, end, 0), colors);
    }

    function halo(c, x, y, w, h, ...colors) {
        c.save();
        c.translate(x, y);
        c.scale(w, h);
        c.fillStyle = gradient(c.createRadialGradient(0, 0, 0, 0, 0, 1), colors);
        c.fillRect(-1, -1, 2, 2);
        c.restore();
    }

    function dot(c, x, y, r, color) {
        c.beginPath();
        c.arc(x, y, r, 0, PI * 2);
        c.fillStyle = color;
        c.fill();
    }

    function stroke(c, color, size = 1, opacity = 1) {
        c.strokeStyle = color;
        c.lineWidth = size;
        c.globalAlpha = opacity;
        c.stroke();
        c.globalAlpha = 1;
    }

    function line(c, x, y, u, v, ...style) {
        c.beginPath();
        c.moveTo(x, y);
        c.lineTo(u, v);
        stroke(c, ...style);
    }

    function fill(c, path, color) {
        c.fillStyle = color;
        c.fill(new Path2D(path));
    }

    function label(c, text, x, y, size, light) {
        c.font = size + "px JetBrains, monospace";
        c.textAlign = "center";
        c.fillStyle = light ? charcoal : bone;
        c.fillText(text, x, y);
    }

    function boatLayout(w, h) {
        const compact = stacked.matches;
        const scale = compact ? min(w / 560, .7) : min(1.17, w / 1140);
        const x = compact ? w / 2 : w / 2 + min(287, w * .25);
        const y = h - (compact ? 117 : 153) * scale;
        const detail = max(.52, min(1, scale * min(devicePixelRatio, 2)));
        return { x, y, scale, detail };
    }

    const restingAngle = .32;
    let elevation = restingAngle;
    let targetElevation = restingAngle;
    const hero = document.querySelector(".hero");
    const ocean = hero?.querySelector("canvas");

    function aim(event) {
        targetElevation = restingAngle;
        if (motion.matches || event.pointerType !== "mouse") return;
        const box = hero.getBoundingClientRect();
        const { x, y, scale } = boatLayout(box.width, box.height);
        const { sway, heave, pitch } = shipMotion(states.get(ocean)?.time ?? 0);
        const dx = (event.clientX - box.left - x) / scale - sway;
        const dy = (event.clientY - box.top - y) / scale - heave;
        const u = dx * cos(pitch) + dy * sin(pitch);
        const v = dy * cos(pitch) - dx * sin(pitch);
        if (u > -193 && u < 230 && v > -316 && v < 36) {
            targetElevation = max(.08, min(1.08, .14 - (v + 48) * .0045));
        }
    }

    hero?.addEventListener("pointermove", aim);
    hero?.addEventListener("pointerleave", () => { targetElevation = restingAngle; });

    function edge(c, path, color, width, opacity) {
        c.strokeStyle = color;
        c.lineWidth = width;
        c.globalAlpha = opacity;
        c.stroke(path);
        c.globalAlpha = 1;
    }

    function sail(c, top, foot, bend, gust, red, light, t, detail) {
        const [x0, y0, x1, y1] = top;
        const [x2, y2, x3, y3] = foot;
        const left = (x0 + x2) / 2 + bend;
        const right = (x1 + x3) / 2 + 2;
        const arch = (y2 + y3) / 2 + gust;
        const start = min(x0, x2);
        const width = max(x1, x3) - start;
        const height = y2 - y0;
        const peak = red ? (light ? wine : "#E2D4BC") : (light ? charcoal : bone);
        const lit = red ? (light ? bone : ruby) : (light ? wine : bone);
        const middle = red ? (light ? wine : blood) : (light ? gray : slate);
        const shade = light ? (red ? ruby : paper) : "#180207";
        const rim = new Path2D();
        rim.moveTo(x0, y0);
        rim.lineTo(x1, y1);
        rim.quadraticCurveTo(right, (y1 + y3) / 2, x3, y3);
        rim.quadraticCurveTo((x2 + x3) / 2, arch, x2, y2);
        rim.quadraticCurveTo(left, (y0 + y2) / 2, x0, y0);
        c.fillStyle = gradient(c.createLinearGradient(start, y0, start + width, y3),
            [peak, middle, shade, shade, middle]);
        c.fill(rim);
        c.save();
        c.clip(rim);
        halo(c, x2, y2, width * .86, height * .76, ruby + (light ? "46" : "A0"), ruby + "00");
        const count = max(8, Math.round((x1 - x0 + x3 - x2) * .14 * detail));
        const fold = .37 + .22 * sin(.76 * t + .008 * x2);
        const sweep = .5 + .5 * sin(.61 * t - .012 * x2);
        const tip = x0 === x1;
        c.globalCompositeOperation = light ? "source-over" : "lighter";
        for (let i = 1; i < count; i++) {
            const f = i / count;
            const x = x0 + (x1 - x0) * f;
            const y = y0 + (y1 - y0) * f;
            const u = x2 + (x3 - x2) * f;
            const v = y2 + (y3 - y2) * f + 2 * gust * f * (1 - f);
            const ray = new Path2D();
            ray.moveTo(x, y);
            ray.quadraticCurveTo(left + (right - left) * f, (y + v) / 2, u, v);
            const tint = vertical(c, y, v, tip ? lit + "00" : peak, lit, middle, lit, peak);
            const shine = .22 * exp(-((f - fold) ** 2) / .035) + .14 * exp(-((f - .92) ** 2) / .013)
                + .12 * exp(-((f - sweep) ** 2) / .019);
            edge(c, ray, tint, 4.2 / detail, shine * .2);
            edge(c, ray, tint, .95 / detail, .115 + shine);
        }
        c.globalAlpha = light ? .14 : .24;
        halo(c, start + width * fold, y0 + height * .3, width * .4, height * .6, lit, lit + "00");
        c.globalCompositeOperation = "source-over";
        c.beginPath();
        c.moveTo(x2, y2);
        c.quadraticCurveTo(start + width * .62, y0 + height * .75, x1, y1);
        c.lineTo(x3 + 3, y3 + 12);
        c.lineTo(x2, y2 + 12);
        c.fillStyle = vertical(c, y0, y3, lit + "00", shade, shade + "24");
        c.globalAlpha = .42;
        c.fill();
        const border = gradient(c.createLinearGradient(x0, y0, x3, y3), [peak, lit, middle, ruby, peak]);
        edge(c, rim, border, 11, .1);
        edge(c, rim, border, 4, .2);
        c.restore();
        edge(c, rim, border, 1.1 / detail, .62);
    }

    function schooner(c, t, light, detail) {
        const cord = light ? wine : "#D0C0A4";
        const pole = vertical(c, -320, 0, light ? wine : bone, ruby, light ? ink : bone, wine, cord);
        const breeze = sin(t * 1.24) * 3 + sin(t * 2.08);
        const rig = (x, y, u, v) => line(c, x, y, u, v, cord, .86, .45);
        for (const [x, y, length] of [[-62, -315, 68], [44, -264, 42]]) {
            const flag = new Path2D();
            flag.moveTo(x, y);
            flag.bezierCurveTo(x - 19, y - 1 - breeze, x - length * .6, y + 14 + breeze, x - length, y + 5);
            flag.bezierCurveTo(x - length * .55, y + 20 + breeze, x - 23, y + 7 - breeze, x, y + 12);
            c.fillStyle = horizontal(c, x - length, x, wine, ruby, blood, "#D0C0A4");
            c.fill(flag);
        }
        rig(-152, -44, -62, -310);
        rig(-62, -310, -143, -253);
        rig(-62, -310, 44, -260);
        rig(-61, -292, 51, -164);
        rig(-54, -209, 44, -260);
        rig(44, -257, 222, -66);
        rig(47, -196, 162, -42);
        rig(133, -22, 224, -67);
        rig(149, -14, 197, -60);
        rig(126, -101, 75, -41);
        line(c, -41, -24, -62, -320, pole, 1.9, .79);
        line(c, 58, -23, 44, -269, pole, 1.6, .79);
        line(c, -146, -254, -54, -209, pole, 1.7, .79);
        line(c, -193, -69, -44, -55, pole, 2, .79);
        line(c, -38, -199, 50, -166, pole, 1.4, .79);
        line(c, -33, -53, 55, -51, pole, 1.6, .79);
        line(c, 95, -34, 230, -69, pole, 1.7, .79);

        sail(c, [-61, -301, -61, -301], [-140, -254, -55, -215], 17 + breeze, -6, true, light, t, detail);
        sail(c, [-142, -249, -56, -206], [-185, -72, -46, -58], 44 + breeze, -8 + breeze, false, light, t, detail);
        sail(c, [42, -250, 42, -250], [-36, -201, 47, -172], 17 + breeze, -6, true, light, t, detail);
        sail(c, [-36, -195, 48, -163], [-30, -56, 54, -54], 25 + breeze, -9 + breeze, false, light, t, detail);
        sail(c, [55, -182, 55, -182], [67, -53, 150, -60], 21 + breeze, -18 + breeze, true, light, t, detail);
        sail(c, [52, -247, 52, -247], [128, -100, 220, -66], 21 + breeze, -12, false, light, t, detail);

        for (const [x, y, u] of [[-54, -207, -44], [50, -166, 56]]) {
            for (let i = 0; i < 4; i++) {
                line(c, x, y, u - 29 + i * 10, -28, ink, 1.6, .15);
                line(c, x, y, u - 29 + i * 10, -28, cord, .7, .42);
            }
            for (let j = 0; j < 13; j++) {
                const p = .52 + .035 * j;
                const start = x + (u - x - 29) * p;
                line(c, start, y - (y + 28) * p, start + p * 30, y - (y + 28) * p, ink, .85, .28);
            }
        }
        rig(-183, -69, -133, -32);
        rig(-94, -60, -132, -39);
        rig(-31, -53, -15, -33);
        rig(70, -52, 39, -27);
        for (let i = 0; i <= 23; i++) {
            const x = -142 + i * 13;
            const y = -27 - x * x * .00065;
            line(c, x, y, x, y - 7, cord, .95, .47);
        }
        fill(c, "M-113 -32V-48H-65L-60 -35H-11L-6 -27Z", ink);
        line(c, -118, -48, -64, -48, cord, 1.2, .71);
        for (let i = 0; i < 4; i++) line(c, -109 + 11 * i, -44, -103 + 11 * i, -44, bone, 2.2, .72);
        c.save();
        c.translate(157, -56);
        line(c, 0, 0, -2, 13, cord, 2, .72);
        c.rotate(-elevation);
        line(c, -8, 0, 42, 0, cord, 1.5, .8);
        fill(c, "M-9 -2H11L16 0L11 2H-9Z M37 0L34 -3L50 0L34 3Z", cord);
        c.restore();
        const hull = new Path2D("M-155 -45Q-12 -10 180 -48Q156 -34 144 -3L102 22H-83L-144 -22Z");
        c.fillStyle = vertical(c, -46, 4, ruby, garnet, charcoal, ink, wine);
        c.fill(hull);
        edge(c, hull, pole, 1.25, .82);
        c.beginPath();
        c.moveTo(-146, -48);
        c.quadraticCurveTo(-10, -18, 175, -54);
        stroke(c, cord, .85, .65);
        c.save();
        c.clip(hull);
        for (let i = 0; i < 9; i++) {
            c.beginPath();
            c.moveTo(-159, -39 + i * 3.6);
            c.quadraticCurveTo(-12, -5 + i * 3, 181, -43 + i * 3.6);
            stroke(c, i === 0 ? bone : ruby, i === 0 ? 1.3 : .95, i === 0 ? .6 : .52);
        }
        for (let i = -6; i <= 6; i++) dot(c, i * 21, -14 - i * i * .29, 1.38, "#D0C0A4");
        c.restore();
    }

    const firstDive = Math.random();
    const diveInterval = 22;

    function divePosition(w, scene, scale, slot) {
        const inset = 210 * scale;
        if (stacked.matches) return inset + (w - 2 * inset) * slot;
        const bow = scene.x + 190 * scene.scale + inset;
        const stern = scene.x - 175 * scene.scale - inset;
        if (bow < w - inset) {
            if (slot >= .75) return bow + (w - inset - bow) * (slot - .75) * 4;
            slot /= .75;
        }
        return inset + (stern - inset) * slot;
    }

    function whale(c, t, water, w, scene, light) {
        const elapsed = t + diveInterval - 4;
        const p = elapsed % diveInterval / 7;
        if (p >= 1 || motion.matches) return;
        const scale = scene.scale * (stacked.matches ? .43 : .54);
        const slot = (firstDive + Math.floor(elapsed / diveInterval) * .382) % 1;
        const x = divePosition(w, scene, scale, slot);
        const ease = v => {
            const u = min(1, max(0, v));
            return u * u * (3 - 2 * u);
        };
        const rise = ease(p / .34);
        const dive = ease((p - .32) / .46);
        const sink = ease((p - .75) / .25);
        const pivot = x + (181 - 241 * p - 60 * dive) * scale;
        const depth = 142 - 98 * rise - 102 * dive + 186 * sink;
        const rim = light ? wine : "#E2D4BC";
        const skin = light ? paper : ink;
        const side = light ? "#E2D4BC" : deep;
        const back = new Path2D("M-303 4C-299 -32 -215 -59 -150 -52Q-127 -50 -108 -55Q-93 -58 -89 -65Q-87 -53 -96 -48C-62 -42 -39 -16 0 -10L0 10C-81 13 -140 65 -244 31Q-284 25 -303 4Z");
        c.save();
        c.translate(pivot, water(pivot - 145 * (1 - dive) * scale) + depth * scale);
        c.scale(scale, scale);
        c.rotate(.15 - 1.64 * dive ** 2);
        c.fillStyle = vertical(c, -55, 14, light ? gray : wine, skin, side);
        c.fill(back);
        edge(c, back, rim, 1.6, .77);
        for (let i = 1; i < 6; i++) {
            const band = new Path2D();
            band.moveTo(-297, 7);
            band.bezierCurveTo(-206, -87 + i * 9, -90, -30 + i * 6, -7, -10 + i * 3);
            edge(c, band, horizontal(c, -290, -5, ruby + "00", rim, ruby), 1.2, .44 - .05 * i);
        }
        c.rotate(PI / 2);
        const span = 7 + 75 * dive ** 2;
        const tip = 11 + 33 * dive;
        const flukes = new Path2D();
        flukes.moveTo(-10, 2);
        flukes.bezierCurveTo(-13, -18, -span * .78, -6, -span, -tip - 6 * dive);
        flukes.quadraticCurveTo(-span * .42, -tip - 7 * dive, -4, -19);
        flukes.lineTo(0, -12);
        flukes.lineTo(4, -19);
        flukes.quadraticCurveTo(span * .42, -tip + 4 * dive, span, -tip + 6 * dive);
        flukes.bezierCurveTo(span * .78, -8, 13, -18, 10, 2);
        c.fillStyle = horizontal(c, -span, span, side, skin, side);
        c.fill(flukes);
        edge(c, flukes, rim, 1.65, .82);
        for (const sign of [-1, 1]) {
            for (let i = 1; i <= 3; i++) {
                const u = sign * span;
                const filament = new Path2D();
                filament.moveTo(sign * 6, -3 - i * 3);
                filament.quadraticCurveTo(u * .51, -11 - i * 6, u * .94, -tip + sign * 6 * dive + 2);
                edge(c, filament, rim, 1.1, .24 * dive);
            }
        }
        c.restore();
    }

    function waveHeight(u, t, layer = 0) {
        const swell = 17 * sin(.0043 * u + t * .93 - 1.18 + layer * .31)
            + 5 * sin(.0075 * u + t * 1.29 + 1.12 - layer * .47);
        const phase = t * (.9 + layer * .09) + layer * 2.3;
        const p = u * .02 + phase;
        const chop = .78 * sin(p + .6 * sin(.037 * u + phase))
            + .32 * sin(.04 * u + 1.4 * phase) + .45 * cos(.009 * u + layer - .52 * t);
        return swell + (5 + layer * 2.7) * chop;
    }

    function shipMotion(t) {
        const sway = 4 * cos(.98 * t);
        const stern = waveHeight(sway - 118, t);
        const bow = waveHeight(sway + 118, t);
        const heave = 1 + (stern + 2 * waveHeight(sway, t) + bow) / 4;
        const pitch = Math.atan2(bow - stern, 236) * .79;
        return { sway, heave, pitch };
    }

    function foam(c, center, baseline, scale, t, light) {
        c.save();
        c.translate(center, baseline);
        c.scale(scale, scale);
        const crest = x => waveHeight(x, t);
        const color = light ? blood : "#D0C0A4";
        for (let i = 0; i < 32; i++) {
            const front = i % 2 === 0;
            const p = (i * .618 + t * .42) % 1;
            const x = front ? 159 - 103 * p : -97 - 185 * p;
            const y = crest(x) + sin(i * 4.7) * 5 * p;
            const len = 4 + (front ? 16 : 34) * p;
            const lift = front ? -8 * (1 - p) : -2;
            c.beginPath();
            c.moveTo(x - len, crest(x - len) + 2);
            c.quadraticCurveTo(x - len * .35, y + lift, x, y);
            stroke(c, color, 1.45, sin(PI * p) ** 2 * (front ? .54 : .32));
        }
        c.restore();
    }

    function waves(c, w, h, t, light, scene) {
        const { x, y, scale, detail } = scene;
        const base = light ? paper : ink;
        const compact = stacked.matches;
        const offsets = [0, .12, .28, .47, compact ? .64 : .71, 1.13];
        const step = max(4, 6 * scale);
        const crest = (px, j) => {
            const amplitude = compact && j >= 4 ? .55 : 1;
            return y + offsets[j] * (h - y) + scale * amplitude * waveHeight((px - x) / scale, t, j);
        };
        const height = offsets.map((_, j) => {
            const row = [];
            for (let px = -1; px <= w + step; px += step) row.push(crest(px, j));
            return row;
        });
        const strands = light ? horizontal(c, 0, w, wine, gray, wine, ruby, blood)
            : horizontal(c, 0, w, blood, ruby, blood, ruby, blood);
        const shine = light ? wine : "#E2D4BC";
        for (let j = 0; j < offsets.length - 1; j++) {
            const level = y + offsets[j] * (h - y);
            const from = height[j];
            const to = height[j + 1];
            const drift = from.map((_, i) => 5 * scale * sin(i * step / scale * .0155 + t * .57 + j));
            const path = f => {
                const band = new Path2D();
                for (let i = 0; i < from.length; i++) {
                    band.lineTo(i * step - 1, from[i] + f * (to[i] - from[i]) + f * (1 - f) * drift[i]);
                }
                return band;
            };
            if (j === (compact ? 4 : 3)) whale(c, t, px => crest(px, j), w, scene, light);
            const rim = path(0);
            const body = new Path2D(rim);
            body.lineTo(w + step, h);
            body.lineTo(-1, h);
            c.fillStyle = vertical(c, level - (12 + 2 * j) * scale, level + (24 + 6 * j) * scale,
                light ? "#E2D4BC" : garnet, base, base);
            c.fill(body);
            const beam = x + scale * (118 * sin(.68 * t + .9 * j) - 68);
            c.save();
            c.clip(body);
            halo(c, beam, level, 185 * scale, (22 + 4 * j) * scale, ruby + (light ? "1A" : "4C"), ruby + "00");
            const count = max(3, Math.round((6 + 2.45 * j) * detail));
            for (let k = 1; k < count; k++) {
                const p = k / count;
                const thread = path(p);
                const intensity = .19 + .19 * (1 - p) ** 3 + .16 * (.5 + .5 * cos(t * 1.14 - 3.3 * p - j * 1.87)) ** 3;
                const center = beam + scale * (p * 108 - 55 + j * 10);
                const tint = horizontal(c, center - 122 * scale, center + 122 * scale, shine + "00", shine, shine + "00");
                edge(c, thread, strands, scale / detail, intensity * (light ? .51 : .98));
                edge(c, thread, tint, scale / detail, intensity * .64);
            }
            c.restore();
            edge(c, rim, strands, scale * 6, .075);
            edge(c, rim, strands, scale * 1.25, .74);
            for (let i = 0; i < 4; i++) {
                const phase = .22 + .26 * i - .041 * t - .062 * j;
                const u = (phase - Math.floor(phase)) * (w + 180 * scale) - 90 * scale;
                const r = scale * (64 + 19 * sin(.78 * t + j + i * 6.48));
                const glint = horizontal(c, u - r, u + r, shine + "00", shine, shine + "00");
                edge(c, rim, glint, 1.55 * scale, .64);
                halo(c, u, crest(u, j), 17 * scale, 5 * scale, shine + "39", shine + "00");
            }
            if (j === 0) foam(c, x, level, scale, t, light);
        }
        const fade = y + (h - y) * (compact ? .56 : .38);
        c.fillStyle = vertical(c, fade, h, base + "00", base + "73", base);
        c.fillRect(0, fade, w, h - fade + 1);
    }

    function currents(c, w, h, t, light, delta) {
        const base = light ? paper : ink;
        c.fillStyle = base;
        c.fillRect(0, 0, w, h);
        if (motion.matches) elevation = targetElevation = restingAngle;
        else elevation += (targetElevation - elevation) * (1 - exp(-delta * 7));
        const scene = boatLayout(w, h);
        const { x, y, scale, detail } = scene;
        c.save();
        c.translate(x, y);
        c.scale(scale, scale);
        if (!light) halo(c, 0, -40, 530, 295, deep, shadow + "88", ink + "00");
        halo(c, 35, -90, 425, 254, light ? wine + "20" : blood + "78", base + "00");
        halo(c, -50 + 24 * sin(t * .68), -23, 360, 91, ruby + (light ? "19" : "50"), base + "00");
        const { sway, heave, pitch } = shipMotion(t);
        c.translate(sway, heave);
        c.rotate(pitch);
        schooner(c, t, light, detail);
        c.restore();
        waves(c, w, h, t, light, scene);
    }

    function litEdge(c, path, color, width = 1, opacity = .8) {
        edge(c, path, color, 5 * width, .1 * opacity);
        edge(c, path, color, width, opacity);
    }

    function contours(c, w, h, profile, count, ground, strands, rim) {
        const step = max(3, w / 320);
        const rows = Array.from({ length: count + 1 }, () => new Path2D());
        for (let x = -1; x < w + step; x += step) {
            const top = profile(x, 0);
            const bottom = profile(x, 1);
            for (let i = 0; i <= count; i++) rows[i].lineTo(x, top + (bottom - top) * i / count);
        }
        if (ground) {
            const bed = new Path2D(rows[0]);
            bed.lineTo(w + step, h);
            bed.lineTo(-1, h);
            c.fillStyle = ground;
            c.fill(bed);
        }
        litEdge(c, rows[0], rim, 1.12);
        for (let i = 1; i <= count; i++) {
            edge(c, rows[i], strands, .88, .54 * (1 - i / (count + 1)) ** 1.4);
        }
    }

    function wreck(c, t, light) {
        const rim = light ? wine : "#D0C0A4";
        const dark = light ? paper : ink;
        const spar = vertical(c, -186, 0, rim, ruby, rim, wine);
        const rigging = new Path2D("M-162 -71Q-136 -97 -139 -167C-97 -107 -72 -9 40 -89M-138 -166L-47 -32M-105 -118L-115 -50M-105 -118L-66 -39M40 -88Q94 -49 141 -112M137 -75L200 -146");
        edge(c, rigging, rim, .93, .62);
        const mast = new Path2D("M-66 -29L-149 -179L-140 -170L-144 -183L-59 -30ZM59 -56L32 -105L38 -99L36 -108L64 -56Z");
        c.fillStyle = spar;
        c.fill(mast);
        edge(c, mast, rim, .84, .65);
        const yard = new Path2D("M-162 -83L-49 -162M-131 -58L-34 -32M85 -82L205 -150");
        edge(c, yard, spar, 2.2, .94);
        const cloth = new Path2D();
        const lift = 4 * cos(t * .59);
        cloth.moveTo(-128, -106);
        cloth.lineTo(-56, -157);
        cloth.bezierCurveTo(-45, -80, 17, -106 + lift, 35, -45);
        cloth.bezierCurveTo(21, -80, -22, -65, -41, -99);
        cloth.quadraticCurveTo(-41, -78, -15, -65 + lift);
        cloth.quadraticCurveTo(-80, -86, -70, -128);
        cloth.quadraticCurveTo(-73, -101, -88, -72 + lift);
        cloth.quadraticCurveTo(-78, -125, -128, -106);
        c.fillStyle = gradient(c.createLinearGradient(-82, -152, -35, -70),
            light ? [wine, gray, bone, paper] : ["#D0C0A4", wine, shadow, wine]);
        c.fill(cloth);
        c.save();
        c.clip(cloth);
        const threads = vertical(c, -146, -45, rim, light ? wine : bone, ruby, rim);
        for (let i = 0; i < 24; i++) {
            const u = -124 + 2.9 * i;
            c.beginPath();
            c.moveTo(u, -110 - i * 2.12);
            c.bezierCurveTo(u + 10, -83, u + 64, -105 + lift, u + 91, -47);
            stroke(c, threads, 1, .26 + .28 * cos(i * .22) ** 2);
        }
        c.restore();
        edge(c, cloth, threads, 1, .68);
        const stern = new Path2D("M-185 -80L-123 -65L-112 -53L-37 -32L-55 -30L-34 -21L-58 -22L-48 -11L-24 3L-35 17H-134Q-164 0 -185 -80Z");
        const bow = new Path2D("M17 -42L45 -55L61 -71Q104 -86 162 -128C136 -90 155 -36 70 36H12L28 -7L13 -12L42 -26L21 -23L34 -37Z");
        const hull = new Path2D(stern);
        hull.addPath(bow);
        c.fillStyle = vertical(c, -129, 26, light ? gray : wine, light ? bone : shadow, dark, light ? gray : garnet);
        c.fill(hull);
        c.save();
        c.clip(hull);
        const planks = horizontal(c, -172, 162, rim, blood, ruby, blood, rim);
        for (let i = 0; i < 20; i++) {
            const y = i * 5;
            c.beginPath();
            c.moveTo(-190, -76 + y);
            c.quadraticCurveTo(-126, -51 + y, -21, -24 + y);
            c.moveTo(9, -29 + y);
            c.quadraticCurveTo(87, -55 + y, 162, -118 + y);
            stroke(c, planks, i === 1 ? 2 : 1, i === 1 ? .93 : .62);
        }
        const gap = new Path2D("M17 -27L61 -37L50 -28L87 -41L61 -23L87 -30L60 -15L75 -18L44 16H12Z");
        c.fillStyle = light ? charcoal : night;
        c.fill(gap);
        edge(c, gap, planks, 1, .82);
        c.clip(gap);
        for (let u = 35; u < 100; u += 12) {
            c.beginPath();
            c.moveTo(u, -48);
            c.quadraticCurveTo(u - 5, -9, u - 35, 26);
            stroke(c, light ? gray : ruby, 2.85, .85);
            stroke(c, rim, .75, .72);
        }
        c.restore();
        litEdge(c, hull, spar, 1.26);
        for (let i = 0; i < 8; i++) {
            const u = 42 + 13 * i;
            const v = -19 - .44 * u - .0012 * u * u;
            dot(c, u, v, 2.45, rim);
            dot(c, u, v, 1.68, ink);
        }
        const rail = new Path2D("M62 -79Q99 -90 156 -132M-190 -89L-119 -72L-108 -60");
        for (let i = 0; i <= 8; i++) {
            const u = i / 8;
            const a = 62 + 74 * u + 20 * u * u;
            const b = -79 - 22 * u - 31 * u * u;
            line(c, a, b, a - 2, b + 9, rim, .88, .7);
        }
        for (let i = 0; i < 8; i++) {
            const u = -187 + 9 * i;
            line(c, u, -88 + i * 2.15, u + 3, -79 + i * 2.15, rim, 1, .65);
        }
        edge(c, rail, rim, .95, .85);
        for (let i = 0; i < 6; i++) {
            const u = -168 + i * 9;
            line(c, u, -67 + 3 * i, u + 2, -60 + 3 * i, rim, 3, .68);
        }
    }

    function kelp(c, x, y, size, t, light, blades) {
        const tip = light ? blood : "#D0C0A4";
        const shade = light ? bone : shadow;
        c.save();
        c.translate(x, y + 4 * size);
        c.scale(size, size);
        const color = vertical(c, -107, 0, ruby, light ? bone : wine, shade);
        const vein = vertical(c, -110, 0, tip, ruby, light ? wine : blood);
        for (let i = 0; i < blades; i++) {
            const f = 2 * i / (blades - 1) - 1;
            const seed = 3.64 * i + 1.73 * blades;
            const length = (1 - .53 * f * f) * (91 + 21 * cos(seed));
            const width = 4.2 + 1.8 * sin(seed);
            const phase = t * .65 + x * .012 + .5 * f;
            const blade = new Path2D();
            const midrib = new Path2D();
            const spine = [];
            for (let j = 0; j <= 22; j++) {
                const p = j / 22;
                const twist = phase - 5 * p + seed;
                const bend = 19 * p ** 1.7 * sin(phase - 2.4 * p) + 9 * sin(twist - 2 * p) * p;
                const u = (12 + 33 * p) * f + bend;
                const v = -length * p;
                const r = width * sin(PI * p) ** .7 * (.67 + .33 * cos(2 * twist));
                blade.lineTo(u - r, v);
                midrib.lineTo(u, v);
                spine.push([u + r, v]);
            }
            for (let j = spine.length - 1; j >= 0; j--) blade.lineTo(...spine[j]);
            c.fillStyle = color;
            c.fill(blade);
            edge(c, blade, vein, .96, .88);
            edge(c, midrib, vein, .95, .7);
        }
        c.restore();
    }

    function bubbles(c, x, y, s, t, light) {
        const rim = light ? wine : bone;
        const travel = min(y - 8, s * 124);
        const release = [0, .07, .18, .45, .49, .58, .82];
        for (let i = 0; i < release.length; i++) {
            const p = (t * .145 + release[i]) % 1;
            const u = x + s * p * (28 + 12 * sin(5 * p + t * .7) + 15 * cos(i * 5));
            const v = y - travel * p * (.75 + .25 * p);
            const r = (.94 + (i * 1.79 % 3)) * (.8 + .49 * p) * max(.7, s);
            const intensity = min(1, p * 12, (1 - p) * 4);
            c.beginPath();
            c.arc(u, v, r, 0, 2 * PI);
            stroke(c, rim, .86, .59 * intensity);
            c.beginPath();
            c.arc(u, v, r * .69, 3.6, 4.94);
            stroke(c, rim, 1.12, .9 * intensity);
        }
    }

    function anglerfish(c, x, y, s, t, light, facingRight = false) {
        const rim = light ? wine : "#E2D4BC";
        const key = light ? ruby : bone;
        const tail = sin(1.57 * t);
        const beat = sin(1.57 * t - .86);
        const pulse = .5 + .35 * cos(t * 1.4) + .15 * sin(t * 2.65);
        const width = max(1.6, .62 / s);
        c.save();
        c.translate(x + 42 * s * sin(t * .31), y + s * (16 * sin(t * .59) + 3 * tail));
        c.scale(facingRight ? -s : s, s);
        c.rotate(-.09 + .075 * cos(t * .67));

        const u = -105 + 7 * sin(t * .82);
        const v = -46 + 6 * cos(t * .99);
        const radius = 121 + 17 * pulse;
        const brightness = min(1, .4 + 1.4 * s);
        c.globalAlpha = brightness;
        halo(c, u, v, radius * 1.25, radius, light ? ruby + "24" : ruby + "80", ruby + "00");
        c.globalAlpha = 1;
        const ribs = horizontal(c, -77, 88, key, light ? blood : ruby, light ? wine : blood, rim);
        const fin = (a, b, length, height, angle, bend) => {
            c.save();
            c.translate(a, b);
            c.rotate(angle);
            const rays = horizontal(c, 0, length, rim, blood, rim);
            const fan = new Path2D();
            fan.moveTo(0, -5);
            fan.bezierCurveTo(.4 * length, -5, .61 * length, bend - height * .74, length, bend - height);
            fan.quadraticCurveTo(.87 * length, bend, length, bend + height);
            fan.bezierCurveTo(.52 * length, bend + .6 * height, .33 * length, 6, 0, 5);
            c.fillStyle = horizontal(c, 0, length, light ? wine : garnet, light ? bone : wine, light ? blood : ruby);
            c.fill(fan);
            edge(c, fan, rays, width, .92);
            for (let i = -2; i <= 2; i++) {
                const f = i / 3;
                c.beginPath();
                c.moveTo(0, 4 * f);
                c.quadraticCurveTo(.51 * length, .35 * bend + height * .43 * f, length * .95, bend + height * f);
                stroke(c, rays, width, .55);
            }
            c.restore();
        };
        fin(57, 1, 51 + 4 * beat, 23 + 2 * beat, tail * .14, 7 * beat);
        fin(10, 21, 48, 11, .21, 3 * beat);
        const dorsal = new Path2D("M-9 -27Q9 -48 5 -56Q19 -49 26 -40L27 -47Q44 -39 51 -16L59 -23L60 1Z");
        c.fillStyle = vertical(c, -53, 0, light ? gray : ruby, light ? bone : shadow, wine);
        c.fill(dorsal);
        edge(c, dorsal, ribs, width, .9);
        const body = new Path2D("M-73 -16C-61 -34 -49 -45 -29 -45C17 -47 41 -9 68 -6L68 7C42 9 33 28 -6 38Q-58 54 -79 4Q-58 17 -32 6Q-41 -8 -73 -16Z");
        c.fillStyle = gradient(c.createLinearGradient(-55, -43, 4, 43),
            light ? [paper, bone, gray, bone, wine] : [bone, blood, garnet, night, wine]);
        c.fill(body);
        c.save();
        c.clip(body);
        const threads = horizontal(c, -66, 67, rim, light ? wine : bone, ruby, rim);
        for (let i = 0; i <= 10; i++) {
            const a = i / 10;
            c.beginPath();
            c.moveTo(-72, -16 + 32 * a);
            c.bezierCurveTo(-30, -94 + 171 * a, 23, -8 + 24 * a, 70, -6 + 12 * a);
            stroke(c, threads, width, .52);
        }
        halo(c, -57, -33, 68, 49, key + "62", key + "00");
        c.restore();
        litEdge(c, body, ribs, width, .91);
        edge(c, new Path2D("M-23 -29Q6 -3 -24 28M-16 -26Q13 -1 -16 23"), rim, width, .56);
        fin(-5, 4, 40, 11, .48 + .12 * beat, 4.5 * tail);
        fill(c, "M-73 -16Q-41 -8 -32 6Q-58 17 -79 4Q-72 -1 -73 -16Z", night);
        fill(c, "M-70 -15L-67 -5L-65 -13L-60 -5L-58 -11L-53 -4L-51 -8ZM-74 6L-69 -2L-69 8L-62 0L-61 9L-55 2L-54 10L-49 4L-48 10Z", bone);
        edge(c, new Path2D("M-73 -16Q-41 -8 -32 6Q-58 17 -79 4"), key, width, .96);
        dot(c, -43, -22, 6.3, rim);
        dot(c, -43, -22, 4.7, night);
        dot(c, -44, -23, 1.65, bone);
        const stalk = new Path2D();
        stalk.moveTo(-31, -44);
        stalk.bezierCurveTo(-42, -95, -100 + 4 * sin(.67 * t), -102, u, v);
        litEdge(c, stalk, vertical(c, -90, -45, rim, key), width * 1.2, .95);
        const glow = 28 + 9 * pulse;
        c.globalAlpha = brightness;
        halo(c, u, v, 62, 62, light ? ruby + "64" : blood, ruby + "00");
        halo(c, u, v, glow, glow, key, key + "00");
        dot(c, u, v, 7.5 + pulse, key);
        dot(c, u - .5, v - 1, 4.2, light ? bone : paper);
        c.restore();
    }

    function seabed(c, w, h, t, light) {
        const base = light ? paper : ink;
        const distance = min(396, w * .217);
        const x = w / 2 - distance;
        const height = u => h * (.675 + .041 * cos(12 * u / w - .65) + .024 * sin(23 * u / w + 1.2));
        const s = min(1.16, w / 825, (height(x) - .09 * h) / 177);
        const fishScale = min(.445, w / 1700, h / 695);
        c.fillStyle = base;
        c.fillRect(0, 0, w, h);
        halo(c, x, height(x), s * 407, min(height(x), s * 186), light ? wine + "24" : deep, base + "00");
        const aboveWreck = w < 700;
        anglerfish(c, aboveWreck ? x + .023 * w : w * .087, h * (aboveWreck ? .19 : .314),
            fishScale * .58, t * .83 + 4.2, light, true);
        anglerfish(c, w * .828, h * .266, fishScale * .73, t * .93 - 3.7, light);
        anglerfish(c, w - x - min(94, w * .066), h * .437, fishScale, t, light);
        c.save();
        c.translate(x, height(x) + 11 * s);
        c.scale(s, s);
        wreck(c, t, light);
        c.restore();
        bubbles(c, x + 107 * s, height(x) - 69 * s, s, t, light);
        const shine = light ? wine : "#D0C0A4";
        const ground = vertical(c, h * .5, h, light ? bone : deep, base, base);
        const strands = horizontal(c, 0, w, blood, light ? gray : ruby, wine, ruby, blood);
        const plants = [
            [[w * .026, 1.2, 9], [x - 164 * s, .71, 7], [x + 148 * s, .51, 6], [w * .967, 1.28, 10]],
            [[w * .077, .59, 7], [x - 118 * s, .41, 6], [w - x + 128 * s, .64, 7], [w * .914, .8, 8]],
            [[w * .014, .64, 7], [x + 118 * s, .38, 5], [w * .987, .79, 7]]
        ];
        for (let j = 0; j < plants.length; j++) {
            const ridge = (u, p) => height(u) + h * (.074 * j + j * .034 * sin(u * .009 - j)
                + p * (.18 + .085 * cos(u * .014 + j * 1.6)));
            for (const [u, size, count] of plants[j]) {
                kelp(c, u, ridge(u, 0), size * s * .82, t, light, count);
            }
            const rim = horizontal(c, 0, w, ruby, j === 0 ? shine : blood, wine, ruby, j === 1 ? shine : blood, wine, ruby);
            contours(c, w, h, ridge, Math.round(h / 22), ground, strands, rim);
        }
        c.fillStyle = vertical(c, .63 * h, h, base + "00", base + "49", base);
        c.fillRect(0, .63 * h, w, .37 * h + 1);
    }

    const skiffStats = { name: "Harpoon", disk: 14.15, pss: 170.11 };
    const shipStats = { name: "Podman Desktop", disk: 448.41, pss: 897.96 };
    // Areas enclosed by the two hull paths, excluding rails and the offscreen stern.
    const skiffArea = 3464 + 2 / 3;
    const shipArea = 30061 + 1 / 3;
    const skiffScale = Math.sqrt(shipArea / skiffArea * skiffStats.disk / shipStats.disk);
    const shipDraft = 46;
    const skiffDraft = shipDraft * skiffStats.pss / shipStats.pss;

    function draft(c, w, h, t, light) {
        const sea = h * .518;
        const text = min(13, max(11, w / 37));
        const rim = light ? wine : "#E2D4BC";
        const steel = light ? charcoal : "#D0C0A4";
        const sx = w / 532;
        const sy = h / 232;
        const swell = u => sea + sy * (3 * sin(10 * u + t * .8) + 1.4 * cos(u * 21 - t * .66));
        const x = .234 + .016 * sin(t * .52);
        halo(c, w * x, sea, .28 * w, .39 * h, light ? ruby + "34" : garnet, ruby + "00");
        c.save();
        c.translate(w * x, swell(x));
        c.scale(sx, sy);
        c.translate(0, skiffDraft);
        c.rotate(Math.atan2(swell(x + .06) - swell(x - .06), .12 * 532 * sy));
        c.scale(skiffScale, skiffScale);
        c.translate(0, -4);
        const skiff = new Path2D("M-79 -22Q-8 -12 82 -33Q70 -5 39 4H-48Q-66 2 -79 -22Z");
        const rail = horizontal(c, -79, 82, bone, ruby, bone, scarlet, bone);
        c.fillStyle = vertical(c, -33, 3, ruby, scarlet, wine, shadow);
        c.fill(skiff);
        c.save();
        c.clip(skiff);
        halo(c, 46 * cos(.64 * t), -10, 52, 26, scarlet, ruby + "00");
        for (let i = 1; i < 6; i++) {
            c.beginPath();
            c.moveTo(-79, -22 + i * 5);
            c.quadraticCurveTo(-8, -12 + i * 5, 82, -33 + i * 5);
            stroke(c, rail, 1.5, .8 - .09 * i);
        }
        c.restore();
        litEdge(c, skiff, rail, 1.8, .95);
        edge(c, new Path2D("M-76 -22Q-8 -27 80 -33M-49 -20L-38 -24M-12 -20L0 -27M26 -23L38 -29"), rim, 1.5, .86);
        c.restore();

        c.save();
        c.translate(244 * sx, swell(.74));
        c.scale(sx, sy);
        c.translate(0, shipDraft - 64);
        const hull = new Path2D("M288 64H105C55 64 52 42 34 20L0 -60Q66 -52 127 -52H288");
        const silver = horizontal(c, 0, 298, steel, gray, slate, steel, slate);
        c.fillStyle = vertical(c, -60, 64, light ? gray : slate, light ? bone : charcoal, light ? "#E2E0DB" : ink);
        c.fill(hull);
        c.save();
        c.clip(hull);
        halo(c, 71 + 39 * sin(.51 * t), -31, 114, 70, steel + "44", steel + "00");
        for (let i = 0; i <= 23; i++) {
            const depth = i * 4.7;
            c.beginPath();
            c.moveTo(0, -56 + depth * .44);
            c.bezierCurveTo(49, -47 + depth * .61, 42, depth - 48, 125, depth - 48);
            c.lineTo(304, depth - 48);
            stroke(c, silver, .94, i < 2 ? .86 : .43);
        }
        for (let i = 0; i < 13; i++) {
            const u = i * 15;
            c.beginPath();
            c.moveTo(u + 12, -47);
            c.bezierCurveTo(u + 28, -6, u + 24, 44, u + 102, 72);
            stroke(c, steel, .85, .18);
        }
        c.restore();
        litEdge(c, hull, silver, 1.2, .94);
        const deck = u => -52 - 8 * max(0, 1 - u / 127) ** 2;
        for (let u = 6; u < 306; u += 14) line(c, u, deck(u), u, deck(u) - 7, steel, .9, .62);
        edge(c, new Path2D("M6 -66Q65 -59 127 -59H304"), silver, .92, .8);
        dot(c, 43, -35, 5, steel);
        dot(c, 43, -35, 3.8, charcoal);
        const anchor = new Path2D("M43 -35L49 -14M39 -28L51 -31M38 -19Q51 -7 57 -24");
        edge(c, anchor, charcoal, 4, .88);
        edge(c, anchor, light ? gray : bone, 1.14, .83);
        c.restore();
        const flow = (u, p) => swell(u / w + .05 * p) + h * p * (.125 + .045 * cos(13 * u / w + .56 * t));
        const glint = horizontal(c, 0, w, ruby, rim, scarlet, steel, gray, steel);
        const shine = light ? wine : "#D12B42";
        const water = vertical(c, sea, sea + sy * shipDraft, light ? gray + "4A" : slate + "42", light ? paper + "66" : night + "66");
        contours(c, w, h, flow, 8, water, horizontal(c, 0, w, ruby, shine, blood, slate, gray), glint);
        for (const [u, { name, disk, pss }] of [[.234, skiffStats], [.74, shipStats]]) {
            label(c, name, u * w, h * .12, text, light);
            label(c, disk + " MiB disk", u * w, h * .826, text + 1, light);
            label(c, Math.round(pss) + " MiB PSS", u * w, h * .915, text, light);
        }
    }

    const podListingMs = { Harpoon: 7.13, kubectl: 59.84 };

    function sweepAngle(seconds, latencyMs) {
        const simulatedMs = seconds * 4;
        return 2 * PI * (simulatedMs / latencyMs % 1) - PI / 2;
    }

    function scope(c, x, y, r, angle, color, primary, light) {
        c.save();
        c.translate(x, y);
        const face = primary ? wine : slate;
        const rim = light ? (primary ? deep : charcoal) : bone;
        const shine = light ? color : rim;
        halo(c, 0, 0, r * 1.68, r * 1.68, face + (light ? "41" : "CA"), face + "00");
        dot(c, 0, 0, r, light ? paper : night);
        halo(c, 0, 0, r, r, face + (light ? "33" : "89"), face + "00");
        const rings = new Path2D();
        for (let i = 1; i <= 16; i++) {
            const radius = r * i / 16;
            const arc = new Path2D();
            arc.arc(0, 0, radius, 0, 2 * PI);
            if (i % 4 === 0) rings.addPath(arc);
            else edge(c, arc, color, .75, .17);
        }
        edge(c, rings, color, .95, .69);
        for (let i = 0; i < 4; i++) {
            const u = r * cos(i * PI / 4);
            const v = r * sin(i * PI / 4);
            line(c, -u, -v, u, v, color, .84, i % 2 ? .26 : .53);
        }
        const dial = new Path2D();
        dial.arc(0, 0, r, 0, 2 * PI);
        litEdge(c, dial, horizontal(c, -r, r, color, rim, color, color, rim), 1.12, .91);
        c.beginPath();
        for (let i = 0; i < 72; i++) {
            const a = i * PI / 36;
            const end = r + (i % 6 ? 5.5 : 9);
            c.moveTo((r + 3) * cos(a), (r + 3) * sin(a));
            c.lineTo(end * cos(a), end * sin(a));
        }
        stroke(c, color, .96, .84);

        const trail = c.createConicGradient(angle, 0, 0);
        trail.addColorStop(0, color + "00");
        trail.addColorStop(.58, color + "00");
        trail.addColorStop(.86, color + "40");
        trail.addColorStop(1, color + (primary ? "D9" : "AA"));
        dot(c, 0, 0, r, trail);
        for (let i = 0; i < 16; i++) {
            const bearing = i * 2.4 % (2 * PI);
            const range = r * (.23 + .64 * ((i * .286 + .26) % 1));
            const u = range * cos(bearing);
            const v = range * sin(bearing);
            const age = (angle - bearing) / (2 * PI);
            const since = age - Math.round(age);
            const echo = exp(-((since - .028) ** 2) / (since < .028 ? .0015 : .012));
            if (echo > .03) {
                const radius = 4 + echo * 6;
                halo(c, u, v, radius, radius, shine + "80", shine + "00");
                c.beginPath();
                c.arc(u, v, 2.5 + 36 * max(0, since), 0, 2 * PI);
                stroke(c, rim, .95, echo * .72);
            }
            dot(c, u, v, 1.45 + .8 * echo, color);
            c.globalAlpha = .25 + .75 * echo;
            dot(c, u, v, 1.18 + .8 * echo, rim);
            c.globalAlpha = 1;
        }
        c.rotate(angle);
        const beam = horizontal(c, 0, r, shine + "00", shine, rim);
        for (let i = 1; i <= 12; i++) {
            const turn = i * .082;
            line(c, 0, 0, r * cos(turn), -r * sin(turn), beam, .84, .32 * (1 - i / 13));
        }
        line(c, 0, 0, r, 0, color, 4, .43);
        line(c, 0, 0, r, 0, rim, 1.25, .96);
        halo(c, r, 0, 10, 10, shine + "A6", shine + "00");
        dot(c, r, 0, 1.95, rim);
        dot(c, 0, 0, 2.25, rim);
        c.restore();
    }

    function depthContours(c, w, h, light) {
        c.save();
        c.scale(w / 532, h / 232);
        for (let i = 0; i < 8; i++) {
            const d = i * 6;
            c.beginPath();
            c.moveTo(-6, 57 + d * 1.8);
            c.bezierCurveTo(89 - d, 109 + d, 5 - d, 167 + d, 118 - d * 2, 242);
            c.save();
            c.translate(264, -5);
            c.scale(1 - i * .104, 1 - i * .104);
            c.moveTo(-88, 0);
            c.bezierCurveTo(-38, 29, -50, 113, 2, 77);
            c.bezierCurveTo(36, 52, 10, 32, 74, 0);
            c.restore();
            c.moveTo(419 + d * 2, 238);
            c.bezierCurveTo(477 + d, 181 + d, 455 + d * 1.2, 121 + d, 544, 88 + d * 1.35);
            stroke(c, light ? blood : wine, .9, (light ? .16 : .42) * (1 - i / 9));
        }
        c.restore();
    }

    function sonar(c, w, h, t, light) {
        const size = min(13, max(11, w / 37));
        const r = min(w * .177, h * .282);
        const elapsed = motion.matches ? 1.35 : t + .57;
        depthContours(c, w, h, light);
        for (const [name, latency] of Object.entries(podListingMs)) {
            const primary = name === "Harpoon";
            const x = w * (primary ? .25 : .75);
            const color = primary ? (light ? scarlet : "#D12B42") : (light ? slate : gray);
            scope(c, x, h / 2, r, sweepAngle(elapsed, latency), color, primary, light);
            label(c, name, x, h * .125, size, light);
            label(c, latency.toFixed(2) + " ms", x, h * .915, size + 1, light);
        }
    }

    const payloadTokens = { raw: 14292, mcp: 1256 };
    let tokenCount;

    function container(c, x, y, w, h, light, primary, fraction = 1) {
        const metal = light ? charcoal : "#D0C0A4";
        const color = primary ? (light ? ruby : scarlet) : (light ? gray : slate);
        const shade = primary ? garnet : (light ? paper : ink);
        const rim = primary ? "#E2D4BC" : metal;
        c.save();
        c.translate(x, y);
        if (fraction < 1) {
            c.strokeStyle = metal + "43";
            c.lineWidth = .9;
            c.strokeRect(0, 0, w, h);
            c.beginPath();
            c.rect(-.5, -.5, w * fraction + .5, h + 1);
            c.clip();
        }
        c.fillStyle = horizontal(c, 0, w, color, shade, color, shade);
        c.fillRect(0, 0, w, h);
        const slats = vertical(c, 0, h, rim, color, rim, color);
        const count = Math.round(w / 4.5);
        for (let i = 1; i < count; i++) {
            const u = w * i / count;
            line(c, u, 2, u, h - 2, slats, 1, primary ? .71 : .54);
        }
        c.strokeStyle = slats;
        c.lineWidth = 1;
        c.strokeRect(0, 0, w, h);
        line(c, 0, 1.9, w, 1.9, rim, .7, .56);
        c.restore();
    }

    function crane(c, light) {
        const rim = light ? charcoal : bone;
        const steel = horizontal(c, 204, 468, gray, rim, slate, rim, gray);
        const mast = vertical(c, 20, 177, rim, gray, light ? wine : slate, rim);
        const base = new Path2D("M233 177L263 68H272L302 177H293L267 92L241 177Z");
        c.fillStyle = horizontal(c, 233, 302, slate, light ? bone : charcoal, gray);
        c.fill(base);
        edge(c, base, mast, 1.15, .94);
        for (let i = 0; i < 4; i++) {
            const v = 104 + i * 18;
            const a = 4 + i * 4.8;
            line(c, 267 - a, v, 267 + a + 4.8, v + 18, mast, 1, .83);
            line(c, 267 + a, v, 267 - a - 4.8, v + 18, mast, 1, .83);
        }
        const stays = new Path2D("M207 59L267 22L458 59M231 59L267 22L393 59M250 59L267 22L334 59M262 61L267 22L272 61");
        edge(c, stays, steel, 1.03, .84);
        const boom = new Path2D("M204 70V59H467L454 70Z");
        c.fillStyle = vertical(c, 59, 70, light ? gray : slate, light ? paper : ink);
        c.fill(boom);
        litEdge(c, boom, steel, 1.3);
        for (let u = 205; u < 448; u += 18) {
            line(c, u, 59, u + 9, 70, steel, .9, .69);
            line(c, u + 9, 70, u + 18, 59, steel, .9, .69);
        }
        fill(c, "M227 61H252V81H227Z", horizontal(c, 227, 252, slate, light ? paper : ink, slate));
        for (let i = 229; i < 252; i += 4) line(c, i, 62, i, 80, rim, .85, .56);
        const cab = new Path2D("M275 70H298L293 88H275Z");
        c.fillStyle = light ? paper : ink;
        c.fill(cab);
        edge(c, cab, steel, 1.4, 1);
        line(c, 276, 82, 294, 82, steel, 1);
        line(c, 284, 71, 284, 82, steel, .95);
        halo(c, 267, 22, 13, 13, scarlet + "9A", scarlet + "00");
        dot(c, 267, 22, 2.3, light ? wine : bone);
    }

    function cargo(c, w, h, t, light) {
        tokenCount ??= new Intl.NumberFormat("en-US");
        const size = min(13, max(11, w / 37));
        const raw = w * .234;
        const mcp = w * .75;
        const deck = h * .76;
        const width = min(w * .125, h * .28);
        const height = h * .103;
        const load = payloadTokens.raw / payloadTokens.mcp;
        const cycle = motion.matches ? 0 : t * 1.15;
        const lift = .5 + .5 * cos(cycle);
        const x = mcp + w * .055 * lift * sin(cycle * .5);
        const y = deck - height - h * .195 * lift;
        const steel = light ? charcoal : "#D0C0A4";
        const red = light ? wine : "#D12B42";
        halo(c, x, y + height * .65, w * .36, h * .48, light ? ruby + "38" : garnet, ruby + "00");
        halo(c, raw, deck, w * .33, h * .5, slate + (light ? "29" : "48"), slate + "00");
        c.save();
        c.scale(w / 532, h / 232);
        crane(c, light);
        c.restore();
        for (let i = 0; i < load; i++) {
            const left = raw + (i % 3 - 1) * (width + 2) - width / 2;
            const top = deck - height - Math.floor(i / 3) * (height + 2);
            container(c, left, top, width, height, light, false, min(1, load - i));
        }
        const rail = h * .31;
        const cable = vertical(c, rail, y, steel, gray, red);
        for (const side of [-1, 1]) {
            line(c, x + side * width * .24, rail, x + side * width * .38, y - 2, cable, 1.07);
            line(c, x + side * width * .2, rail, x + side * width * .26, y - 2, steel, .74, .64);
        }
        line(c, x - width * .32, rail, x + width * .32, rail, steel, 3);
        line(c, x - width * .44, y - 2, x + width * .44, y - 2, steel, 1.7);
        halo(c, x, y + height, width, height * 1.6, scarlet + (light ? "39" : "87"), ruby + "00");
        container(c, x - width / 2, y, width, height, light, true);
        const quay = horizontal(c, 0, w, slate, steel, slate, red, steel, red);
        line(c, 0, deck + 1, w, deck + 1, quay, 1.3);
        for (let i = 0; i < 6; i++) {
            const v = deck + 3 + i * h * .013;
            const center = x + 5 * sin(1.7 * t + i * 1.2);
            const band = horizontal(c, center - width, center + width, red + "00", red, red + "00");
            const drift = 8 * sin(.9 * t + i);
            line(c, raw - width * 1.52 + drift, v, raw + width * 1.52 - drift, v, slate, .86, .54 - .09 * i);
            line(c, center - width, v, center + width, v, band, 1, (.93 - .15 * i) * (1 - lift * .45));
        }
        label(c, "Raw API · 4 calls", raw, h * .12, size, light);
        label(c, "MCP · 1 call", mcp, h * .12, size, light);
        label(c, tokenCount.format(payloadTokens.raw) + " tokens", raw, h * .915, size + 1, light);
        label(c, tokenCount.format(payloadTokens.mcp) + " tokens", mcp, h * .915, size + 1, light);
    }

    function buoy(c, x, y, scale, lean, primary, signal, light) {
        const color = primary ? (light ? wine : scarlet) : (light ? slate : gray);
        const edgeLight = light ? (primary ? deep : charcoal) : bone;
        const shade = primary ? garnet : charcoal;
        const paint = horizontal(c, -18, 18, color, light ? bone : edgeLight, color, shade, color);
        c.save();
        c.translate(x, y);
        c.rotate(lean);
        c.scale(scale, scale);
        const hull = new Path2D("M-18 -11Q0 -13 18 -11L13 4H-13Z");
        c.fillStyle = paint;
        c.fill(hull);
        edge(c, hull, edgeLight, 1, .81);
        const post = new Path2D("M-10 -11L-4 -36H4L10 -11M-6 -25H6M-6 -20L4 -35M6 -20L-4 -35M-7 -36H7");
        edge(c, post, paint, 1.48, 1);
        line(c, -16, -7, 16, -7, edgeLight, .8, .83);
        halo(c, 0, -41, 24 * signal, 24 * signal, color + (light ? "83" : "CC"), color + "00");
        dot(c, 0, -41, 3, color);
        dot(c, 0, -41, 2.35 * signal, edgeLight);
        c.restore();
    }

    function lighthouse(c, light) {
        const rim = light ? charcoal : bone;
        const red = light ? wine : scarlet;
        const stone = horizontal(c, -24, 24, slate, light ? paper : bone, gray, light ? slate : charcoal, gray);
        const band = horizontal(c, -23, 23, wine, scarlet, blood, shadow, ruby);
        const tower = new Path2D("M-23 -14Q-15 -49 -12 -92H12Q15 -49 23 -14Z");
        c.fillStyle = stone;
        c.fill(tower);
        c.save();
        c.clip(tower);
        fill(c, "M-22 -68Q0 -64 22 -68V-48Q0 -44 -22 -48ZM-26 -31Q0 -28 26 -31V-12H-26Z", band);
        for (let i = -7; i <= 7; i++) {
            c.beginPath();
            c.moveTo(1.58 * i, -92);
            c.quadraticCurveTo(2.04 * i, -49, 3.05 * i, -14);
            stroke(c, light ? ink : bone, .8, .32);
        }
        for (let i = 0; i < 14; i++) {
            const v = -90 + i * 5.5;
            c.beginPath();
            c.moveTo(-24, v);
            c.quadraticCurveTo(0, v + 3.5, 24, v);
            stroke(c, rim, .75, .36);
        }
        c.restore();
        edge(c, tower, rim, 1, .82);
        for (const v of [-80, -60, -40]) line(c, -3, v, -3, v + 6, ink, 3, .92);
        const roof = new Path2D("M-16 -119Q-3 -125 0 -132Q3 -125 16 -119Z");
        c.fillStyle = band;
        c.fill(roof);
        edge(c, roof, red, 1, .9);
        line(c, 0, -131, 0, -140, rim, 1, .88);
        line(c, -20, -91, 20, -91, stone, 3.5);
        for (let i = -2; i <= 2; i++) line(c, i * 9.5, -91, i * 9.5, -100, rim, .88, .82);
        line(c, -19, -100, 19, -100, rim, .85, .83);
        fill(c, "M-11 -96V-118H11V-96Z", horizontal(c, -11, 11, wine, blood, deep));
        for (let i = -2; i <= 2; i++) line(c, i * 5.5, -118, i * 5.5, -96, rim, .9, .82);
        halo(c, 0, -108, 38, 33, light ? scarlet + "99" : scarlet, blood + "00");
        halo(c, 0, -108, 17, 11, bone, bone + "00");
        dot(c, 0, -108, 4.35, paper);
        const island = new Path2D("M-87 17L-57 -7L-40 -11L-27 -21L4 -17L29 -20L44 -10L61 -6L89 17Z");
        c.fillStyle = horizontal(c, -72, 72, slate, light ? paper : ink, charcoal, light ? gray : shadow, slate);
        c.fill(island);
        for (let i = 0; i < 6; i++) {
            c.save();
            c.translate(0, i * 4);
            edge(c, island, stone, 1, .84 - .1 * i);
            c.restore();
        }
    }

    function beacon(c, w, h, t, light) {
        const red = light ? blood : "#D12B42";
        const silver = light ? slate : "#E2D4BC";
        const size = min(13, max(11, w / 37));
        const x = w / 2;
        const water = h * .68;
        const s = min(w / 365, h / 232);
        const lamp = water - 108 * s;
        const rotation = sin(t * .98 - .62);
        const left = w * .211;
        const right = w - left;
        const tide = (u, row) => {
            const phase = 27 * u + 1.8 * t + row * 1.2;
            const roughness = 1.8 + 7.5 * max(0, 1 - 2 * u);
            return water + s * (row * 9 + roughness * (sin(phase) + .48 * sin(2.56 * phase)));
        };
        halo(c, x, water - 39 * s, w * .48, h * .51, light ? ruby + "37" : deep, ruby + "00");
        for (const side of [-1, 1]) {
            const power = (1 + side * rotation) / 2;
            const color = side < 0 ? silver : red;
            const end = x + side * x * (.48 + .56 * power);
            const target = lamp + (water - 42 * s - lamp) * (1.73 - power);
            const beam = horizontal(c, x, end, color, color + "73", color + "00");
            c.beginPath();
            c.moveTo(x, lamp - 4);
            c.lineTo(end, target - 35 * s);
            c.lineTo(end, target + 35 * s);
            c.lineTo(x, lamp + 4);
            c.fillStyle = beam;
            c.globalAlpha = (.11 + .57 * power) * (light ? .72 : 1);
            c.fill();
            c.globalAlpha = 1;
            for (let i = -7; i <= 7; i++) {
                const brightness = .12 + .43 * power * (.5 + .5 * cos(i * .73 - rotation));
                line(c, x, lamp + i * .55, end, target + i * 5 * s, beam, .95, brightness);
            }
        }
        c.save();
        c.translate(x, water);
        c.scale(s, s);
        lighthouse(c, light);
        c.restore();
        const flash = .35 + .65 * (.5 + .5 * cos(2.7 * t)) ** 2;
        buoy(c, left, tide(left / w, 0), s, -.24 + .2 * sin(t * 2.6), false, flash, light);
        buoy(c, right, tide(right / w, 0), s, .045 * sin(t * 1.52), true, 1, light);
        const base = light ? paper : night;
        const ground = vertical(c, water - 8, water + 36, light ? bone : shadow, base, base);
        const strands = horizontal(c, 0, w, slate, silver, ruby, red, blood);
        const crest = horizontal(c, 0, w, slate, silver, ruby, silver, red, ruby);
        for (let j = 0; j < 3; j++) {
            const profile = (u, p) => tide(u / w, j + p * (1.55 + .25 * cos(15 * u / w + t)));
            contours(c, w, h, profile, 5, ground, strands, crest);
        }
        for (let i = 0; i < 6; i++) {
            const width = (13 - i * 1.6) * s;
            const v = water + (6 + i * 4) * s;
            const dx = 4 * sin(2.1 * t + i * 1.3);
            line(c, left - width + dx, v, left + width + dx, v, silver, .93, flash * .6);
            line(c, right - width - dx, v, right + width - dx, v, red, 1.06, .82 - i * .1);
        }
        label(c, "explain", left, h * .14, size, light);
        label(c, "verify", right, h * .14, size, light);
        label(c, "API unhealthy", left, h * .915, size + 1, light);
        label(c, "Stack settled", right, h * .915, size + 1, light);
    }

    const scenes = { currents, draft, sonar, cargo, beacon, seabed };
    const active = new Set();
    const states = new Map();
    let frame = 0;
    let last = 0;

    function schedule() {
        if (!frame && active.size && !document.hidden) frame = requestAnimationFrame(draw);
    }

    function draw(now) {
        frame = 0;
        if (document.hidden || !active.size) return;
        const elapsed = now - last;
        if (!motion.matches && elapsed < 1000 / 30 - 1) {
            schedule();
            return;
        }
        last = now;
        paint(motion.matches ? 0 : min(elapsed * .001, .05));
        if (!motion.matches) schedule();
    }

    function paint(delta) {
        const light = document.documentElement.dataset.theme === "bone";
        for (const canvas of active) {
            const state = states.get(canvas);
            const { width, height } = state;
            if (!width || !height) continue;
            const start = state.context ? null : performance.now();
            const ratio = min(devicePixelRatio, 2, Math.sqrt(2_500_000 / (width * height)));
            if (canvas.width !== Math.round(width * ratio)) canvas.width = Math.round(width * ratio);
            if (canvas.height !== Math.round(height * ratio)) canvas.height = Math.round(height * ratio);
            const c = state.context ??= canvas.getContext("2d", { alpha: false });
            if (!c) {
                active.delete(canvas);
                visible.unobserve(canvas);
                resized.unobserve(canvas);
                continue;
            }
            c.setTransform(canvas.width / width, 0, 0, canvas.height / height, 0, 0);
            c.lineJoin = "round";
            const oceanScene = state.render === currents || state.render === seabed;
            const deferScene = !motion.matches && start !== null && performance.now() - start > 8;
            if (!oceanScene || deferScene) {
                c.fillStyle = light ? paper : oceanScene ? ink : night;
                c.fillRect(0, 0, width, height);
            }
            if (deferScene) {
                schedule();
                return;
            }
            state.time += delta;
            state.render(c, width, height, state.time, light, delta);
        }
    }

    function repaint() {
        if (!document.hidden) paint(0);
    }

    const visible = new IntersectionObserver(entries => {
        for (const { target, isIntersecting } of entries) {
            if (isIntersecting) active.add(target);
            else active.delete(target);
        }
        schedule();
    });
    const resized = new ResizeObserver(entries => {
        for (const { target, contentRect } of entries) {
            const state = states.get(target);
            state.width = contentRect.width;
            state.height = contentRect.height;
        }
        schedule();
    });
    document.addEventListener("harpoon-theme", repaint);
    motion.addEventListener("change", schedule);
    document.addEventListener("visibilitychange", schedule);
    document.fonts.addEventListener("loadingdone", schedule);
    for (const canvas of document.querySelectorAll("canvas")) {
        states.set(canvas, { time: 0, render: scenes[canvas.dataset.scene] });
        visible.observe(canvas);
        resized.observe(canvas);
    }
})();
