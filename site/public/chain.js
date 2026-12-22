// Our subnet, read live from the Bittensor test chain by the visitor's browser: the last block, and when we last wrote the pay.
const NODE = "wss://test.finney.opentensor.ai:443", SECONDS = 12;  // a block
// LastUpdate of subnet 733 (module SubtensorModule), the block where each key last wrote weights; the validator is the first key
const KEY = "0x658faa385070e074c85bf6b568cf0555696e262a16e52255a69d8acd79354146dd02";

/** show(block, seconds since the pay was written) at each new block. Nothing happens if the chain does not answer. */
export function follow(show) {
  let ws, id = 0; const asked = {};
  try { ws = new WebSocket(NODE); } catch { return; }
  const ask = (method, params) => new Promise((ok) => { asked[++id] = ok; ws.send(JSON.stringify({jsonrpc: "2.0", id, method, params})); });
  ws.onopen = () => ask("chain_subscribeNewHeads", []);
  ws.onmessage = async ({data}) => {
    const m = JSON.parse(data); if (m.id) return asked[m.id]?.(m.result);
    const block = parseInt(m.params?.result?.number, 16), list = block && await ask("state_getStorage", [KEY]);
    if (!list) return;
    const bytes = list.slice(4, 20).match(/../g).map((b) => parseInt(b, 16)), wrote = bytes.reduce((a, b, i) => a + b * 256 ** i, 0);  // after the length, one byte
    show(block, (block - wrote) * SECONDS);
  };
}
