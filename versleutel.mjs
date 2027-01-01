// Versleutelt data/*.json met de toegangscode (APP_CODE), zodat de openbare site onleesbaar is zonder code.
import { readdirSync, readFileSync, writeFileSync } from "node:fs";
import { pbkdf2Sync, randomBytes, createCipheriv } from "node:crypto";

const code = process.env.APP_CODE || "";
if (code.length < 10) { console.error("APP_CODE ontbreekt of is korter dan 10 tekens"); process.exit(1); }
const zout = randomBytes(16);
const sleutel = pbkdf2Sync(code, zout, 600000, 32, "sha256");
for (const naam of readdirSync("data").filter(n => n.endsWith(".json"))) {
  const iv = randomBytes(12), c = createCipheriv("aes-256-gcm", sleutel, iv);
  const data = Buffer.concat([c.update(readFileSync(`data/${naam}`)), c.final(), c.getAuthTag()]);
  writeFileSync(`data/${naam}`, JSON.stringify(
    { zout: zout.toString("base64"), iv: iv.toString("base64"), data: data.toString("base64") }));
}
