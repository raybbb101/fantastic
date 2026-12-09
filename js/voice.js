// Push-to-talk keyword spotting with the Web Speech API.
// Recognises 「タンポポ」 / 「たんぽぽ」 / 「蒲公英」 / 「ダンディライオン」 / "dandelion".

const KEYWORD = /(たんぽぽ|タンポポ|蒲公英|ﾀﾝﾎﾟﾎﾟ|たんぽ|タンポ|だんでぃ?らいおん|ダンディ?ライオン|ダンデライオン|ダンデライアン|dandelion|dandy ?lion|tanpopo)/i;

const SUNFLOWER = /(ひまわり|ヒマワリ|向日葵|ﾋﾏﾜﾘ|ひまわ|サンフラワー|sunflower|sun flower|himawari)/i;

/** which flower was named: 'dandelion' | 'sunflower' | null */
export function matchFlower(text) {
  const t = text.replace(/\s+/g, ' ');
  if (SUNFLOWER.test(t)) return 'sunflower';
  if (KEYWORD.test(t)) return 'dandelion';
  return null;
}

export class Voice {
  constructor({ onKeyword, onState }) {
    this.onKeyword = onKeyword;
    this.onState = onState || (() => {});
    const SR = window.SpeechRecognition || window.webkitSpeechRecognition;
    this.supported = !!SR;
    this.listening = false;
    this.fired = false;
    if (!SR) return;
    this.SR = SR;
  }

  _make(lang) {
    const r = new this.SR();
    r.lang = lang;
    r.continuous = true;
    r.interimResults = true;
    r.maxAlternatives = 5;
    r.onresult = (e) => {
      for (let i = e.resultIndex; i < e.results.length; i++) {
        const res = e.results[i];
        for (let k = 0; k < res.length; k++) {
          const t = res[k].transcript || '';
          this.onState('heard', t);
          const f = matchFlower(t);
          if (!this.fired && f) {
            this.fired = true;
            this.onKeyword(t, f);
            this.stop();
            return;
          }
        }
      }
    };
    r.onerror = (e) => this.onState('error', e.error);
    r.onend = () => {
      if (this.rec === r) {
        this.listening = false;
        this.onState('end');
      }
    };
    return r;
  }

  start() {
    if (!this.supported || this.listening) return;
    this.fired = false;
    // Japanese model also returns katakana for "dandelion"
    this.rec = this._make('ja-JP');
    try {
      this.rec.start();
      this.listening = true;
      this.onState('start');
    } catch (e) {
      this.onState('error', String(e));
    }
  }

  stop() {
    if (!this.rec) return;
    const r = this.rec;
    // give the recogniser a moment to flush the final result
    setTimeout(() => { try { r.stop(); } catch (_) {} }, 350);
  }
}
