(() => {
  "use strict";

  function b64ToBytes(b64) {
    const bin = atob(b64);
    const bytes = new Uint8Array(bin.length);
    for (let i = 0; i < bin.length; i += 1) {
      bytes[i] = bin.charCodeAt(i);
    }
    return bytes;
  }

  async function decryptEnvelope(envelope, passcode) {
    if (!window.crypto || !window.crypto.subtle) {
      throw new Error("このブラウザ環境では復号機能が利用できません（HTTPS で開いてください）。");
    }
    if (!passcode) {
      throw new Error("合言葉を入力してください。");
    }
    const enc = new TextEncoder();
    const salt = b64ToBytes(envelope.salt);
    const iv = b64ToBytes(envelope.iv);
    const ct = b64ToBytes(envelope.ct);
    const iterations = Number(envelope.iter || 200000);

    const baseKey = await window.crypto.subtle.importKey(
      "raw",
      enc.encode(passcode),
      "PBKDF2",
      false,
      ["deriveKey"]
    );
    const aesKey = await window.crypto.subtle.deriveKey(
      { name: "PBKDF2", salt, iterations, hash: "SHA-256" },
      baseKey,
      { name: "AES-GCM", length: 256 },
      false,
      ["decrypt"]
    );
    const plainBuf = await window.crypto.subtle.decrypt(
      { name: "AES-GCM", iv },
      aesKey,
      ct
    );
    return JSON.parse(new TextDecoder().decode(plainBuf));
  }

  window.MarketCycleCrypto = { decryptEnvelope };
})();
