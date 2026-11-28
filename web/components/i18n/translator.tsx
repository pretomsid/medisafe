"use client";

/**
 * Bangla UI: translates the website's fixed English text in place, using the dictionary in lib/bn.ts.
 *
 * How it works: after React has rendered, every text node and the placeholder / aria-label / title / alt
 * attributes are looked up in the dictionary (exact text first, then patterns such as "{0} medicines" where {0} is
 * a number, name or date that is kept as it is). A MutationObserver keeps new and changed text translated as the
 * user navigates. Only the text of existing nodes is changed, never the DOM structure, so React keeps working
 * normally. The English original is remembered, so switching back to English restores it exactly.
 *
 * Never translated: anything inside an element with translate="no" (medicine monographs, label quotes, AI answers,
 * user-entered text), form fields, code, and any text that isn't in the dictionary (it simply stays in English).
 */
import { useEffect } from "react";
import { BN } from "@/lib/bn";
import { useLang, type Lang } from "@/lib/i18n";

const ATTRS = ["placeholder", "aria-label", "title", "alt"] as const;
const SKIP_TAGS = new Set(["SCRIPT", "STYLE", "NOSCRIPT", "TEXTAREA", "CODE", "PRE", "SVG", "svg"]);

const norm = (s: string) => s.replace(/[“”]/g, '"').replace(/[‘’]/g, "'").replace(/\s+/g, " ").trim();

type Pattern = { re: RegExp; out: string };
const EXACT = new Map<string, string>();
const PATTERNS: Record<string, Pattern[]> = {};
const ANY: Pattern[] = [];
for (const [en, bn] of Object.entries(BN)) {
  const k = norm(en);
  if (!/\{\d+\}/.test(k)) { EXACT.set(k, bn); continue; }
  const parts = k.split(/(\{\d+\})/);
  // A value followed by a Bangla counter ("{0}টি", "{0}তম", "{0} দিন", "{0} জন", "{0}বার") is always a number, so it
  // must only match digits: "{0} medicines" must not turn "Current medicines" into "Currentটি ওষুধ".
  const numeric = new Set([...bn.matchAll(/\{(\d+)\}(?:টি|তম|বার| দিন| জন)/g)].map((m) => m[1]));
  let src = "^";
  for (const p of parts) {
    if (!/^\{\d+\}$/.test(p)) { src += p.replace(/[.*+?^${}()|[\]\\]/g, "\\$&"); continue; }
    const i = p.slice(1, -1);
    src += numeric.has(i) ? `(?<p${i}>[\\d০-৯][\\d০-৯,.]*)` : `(?<p${i}>.+?)`;
  }
  const pat = { re: new RegExp(src + "$", "s"), out: bn };
  const head = parts[0].slice(0, 3).toLowerCase();
  if (head.length === 3) (PATTERNS[head] ??= []).push(pat);
  else ANY.push(pat);
}

/** Bangla for one string, or null when it isn't in the dictionary. Leading/trailing spaces are kept. */
export function toBangla(raw: string): string | null {
  const m = /^(\s*)([\s\S]*?)(\s*)$/.exec(raw);
  if (!m) return null;
  const core = norm(m[2]);
  if (!core || !/[A-Za-z]/.test(core)) return null;
  let hit = EXACT.get(core) ?? null;
  if (hit == null) {
    for (const p of [...(PATTERNS[core.slice(0, 3).toLowerCase()] ?? []), ...ANY]) {
      const r = p.re.exec(core);
      if (!r?.groups) continue;
      hit = p.out.replace(/\{(\d+)\}/g, (_, i) => { const v = r.groups![`p${i}`] ?? ""; return EXACT.get(norm(v)) ?? v; });
      break;
    }
  }
  return hit == null ? null : m[1] + hit + m[3];
}

// ---- the DOM side ----
type Rec = { orig: string; out: string };
const textRecs = new WeakMap<Text, Rec>();
const attrRecs = new WeakMap<Element, Map<string, Rec>>();

function origOf(t: Text) {
  const r = textRecs.get(t);
  if (r && t.nodeValue === r.out) return r.orig;
  textRecs.delete(t);
  return t.nodeValue ?? "";
}
function write(t: Text, orig: string, out: string) {
  if (t.nodeValue !== out) t.nodeValue = out;
  if (out === orig) textRecs.delete(t);
  else textRecs.set(t, { orig, out });
}

function skipped(el: Element) {
  return SKIP_TAGS.has(el.tagName) || !!el.closest('[translate="no"], [contenteditable="true"]');
}

function processElement(el: Element, lang: Lang) {
  if (skipped(el)) return;
  // attributes
  for (const a of ATTRS) {
    const map = attrRecs.get(el);
    const cur = el.getAttribute(a);
    if (cur == null) continue;
    const r = map?.get(a);
    const orig = r && cur === r.out ? r.orig : cur;
    const out = lang === "bn" ? toBangla(orig) ?? orig : orig;
    if (cur !== out) el.setAttribute(a, out);
    if (out !== orig) { const m = map ?? new Map(); m.set(a, { orig, out }); attrRecs.set(el, m); }
    else map?.delete(a);
  }
  // text children
  const kids = Array.from(el.childNodes);
  const texts = kids.filter((n): n is Text => n.nodeType === Node.TEXT_NODE);
  if (!texts.length) return;
  const onlyText = kids.every((n) => n.nodeType === Node.TEXT_NODE || n.nodeType === Node.COMMENT_NODE);
  if (onlyText && texts.length > 1) {
    // "Checked ", "3", " medicines" rendered as separate nodes: translate the whole sentence
    const origs = texts.map(origOf);
    const out = lang === "bn" ? toBangla(origs.join("")) : null;
    if (out != null) {
      const first = texts.findIndex((_, i) => origs[i].trim() !== "");
      texts.forEach((t, i) => write(t, origs[i], i === Math.max(first, 0) ? out : ""));
      return;
    }
    texts.forEach((t, i) => write(t, origs[i], lang === "bn" ? toBangla(origs[i]) ?? origs[i] : origs[i]));
    return;
  }
  for (const t of texts) {
    const o = origOf(t);
    write(t, o, lang === "bn" ? toBangla(o) ?? o : o);
  }
}

function processTree(root: Element, lang: Lang) {
  processElement(root, lang);
  const walker = document.createTreeWalker(root, NodeFilter.SHOW_ELEMENT);
  for (let n = walker.nextNode(); n; n = walker.nextNode()) processElement(n as Element, lang);
}

export function Translator() {
  const [lang] = useLang();
  useEffect(() => {
    const html = document.documentElement;
    html.lang = lang;
    processTree(html, lang);
    html.classList.remove("i18n-pending");
    if (lang === "en") return;           // everything restored above; nothing to watch
    const pending = new Set<Element>();
    let scheduled = false;
    const flush = () => {
      scheduled = false;
      const els = Array.from(pending);
      pending.clear();
      for (const el of els) if (el.isConnected) processTree(el, lang);
    };
    const obs = new MutationObserver((records) => {
      for (const r of records) {
        if (r.type === "characterData") { if (r.target.parentElement) pending.add(r.target.parentElement); }
        else if (r.type === "attributes") pending.add(r.target as Element);
        else {
          if (r.target.nodeType === Node.ELEMENT_NODE) pending.add(r.target as Element);
          r.addedNodes.forEach((n) => { if (n.nodeType === Node.ELEMENT_NODE) pending.add(n as Element); });
        }
      }
      if (!scheduled && pending.size) { scheduled = true; queueMicrotask(flush); }
    });
    obs.observe(html, { subtree: true, childList: true, characterData: true, attributes: true, attributeFilter: [...ATTRS] });
    return () => obs.disconnect();
  }, [lang]);
  return null;
}

/** Inline script for <head>: hides the page until the Bangla text is in place (max 2.5 s), so English doesn't flash. */
export const LANG_BOOT_SCRIPT = `try{if(localStorage.getItem("medisafe.lang")==="bn"){var d=document.documentElement;d.lang="bn";d.classList.add("i18n-pending");setTimeout(function(){d.classList.remove("i18n-pending")},2500)}}catch(e){}`;
