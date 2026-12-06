import { createHash } from "node:crypto";
import { mkdir, readFile, writeFile } from "node:fs/promises";
import path from "node:path";
import { fileURLToPath } from "node:url";

const repoRoot = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "..");
const siteDir = path.join(repoRoot, "website");
const release = JSON.parse(
  await readFile(path.join(siteDir, "assets/data/release.json"), "utf8")
);

const base = `https://github.com/TajkirHossen-14/TidyFolder/releases/download/v${release.version}`;
const outDir = path.join(siteDir, "downloads");
await mkdir(outDir, { recursive: true });

for (const asset of release.assets) {
  const zip = await fetch(`${base}/${asset.file}`, { redirect: "follow" });
  if (!zip.ok) throw new Error(`ZIP download failed: ${zip.status}`);

  const bytes = Buffer.from(await zip.arrayBuffer());
  const hash = createHash("sha256").update(bytes).digest("hex").toUpperCase();

  if (bytes.length !== asset.size_bytes) throw new Error("ZIP size mismatch");
  if (hash !== asset.sha256.toUpperCase()) throw new Error("ZIP SHA-256 mismatch");

  await writeFile(path.join(outDir, asset.file), bytes);

  const checksum = await fetch(`${base}/${asset.sha256_file}`, { redirect: "follow" });
  if (!checksum.ok) throw new Error(`SHA-256 download failed: ${checksum.status}`);

  const checksumText = await checksum.text();
  if (!checksumText.includes(hash)) throw new Error("Checksum file mismatch");

  await writeFile(path.join(outDir, asset.sha256_file), checksumText);
  console.log(`Downloaded and verified ${asset.file}`);
}
