import { copyFile, mkdir, writeFile } from "node:fs/promises";
import path from "node:path";
import process from "node:process";
import sharp from "sharp";

const projectRoot = path.resolve(import.meta.dirname, "..");
const sourceDir = path.join(projectRoot, "brand-source");
const storedSourcePath = path.join(sourceDir, "vepna-temporary-brand-board.png");
const suppliedSourcePath = process.argv[2] ? path.resolve(process.argv[2]) : null;
const sourcePath = suppliedSourcePath ?? storedSourcePath;
const publicBrandDir = path.join(projectRoot, "public", "brand");
const appDir = path.join(projectRoot, "src", "app");

function unblend(channel, background, alpha) {
  if (alpha <= 0) return 0;
  const opacity = alpha / 255;
  return Math.max(
    0,
    Math.min(255, Math.round((channel - background * (1 - opacity)) / opacity)),
  );
}

await Promise.all([
  mkdir(publicBrandDir, { recursive: true }),
  mkdir(sourceDir, { recursive: true }),
]);
if (suppliedSourcePath && suppliedSourcePath !== storedSourcePath) {
  // Preserve the approved raster bytes exactly. Generated assets are always
  // derived from this checked-in source, never from an already resized logo.
  await copyFile(suppliedSourcePath, storedSourcePath);
}

async function transparentLightCrop(extract) {
  const { data, info } = await sharp(sourcePath)
    .extract(extract)
    .removeAlpha()
    .raw()
    .toBuffer({ resolveWithObject: true });
  const rgba = Buffer.alloc(info.width * info.height * 4);

  for (let source = 0, target = 0; source < data.length; source += 3, target += 4) {
    const red = data[source];
    const green = data[source + 1];
    const blue = data[source + 2];
    const minimum = Math.min(red, green, blue);
    const spread = Math.max(red, green, blue) - minimum;
    const neutralLightness = minimum - spread * 1.5;
    const alpha = Math.max(0, Math.min(255, Math.round((242 - neutralLightness) * 14)));

    rgba[target] = unblend(red, 255, alpha);
    rgba[target + 1] = unblend(green, 255, alpha);
    rgba[target + 2] = unblend(blue, 255, alpha);
    rgba[target + 3] = alpha;
  }

  return sharp(rgba, {
    raw: { width: info.width, height: info.height, channels: 4 },
  }).trim({ background: { r: 255, g: 255, b: 255, alpha: 0 }, threshold: 8 });
}

async function transparentDarkCrop(extract) {
  const { data, info } = await sharp(sourcePath)
    .extract(extract)
    .removeAlpha()
    .raw()
    .toBuffer({ resolveWithObject: true });
  const rgba = Buffer.alloc(info.width * info.height * 4);

  for (let source = 0, target = 0; source < data.length; source += 3, target += 4) {
    const red = data[source];
    const green = data[source + 1];
    const blue = data[source + 2];
    const backgroundDistance = Math.sqrt(
      (red - 4) ** 2 + (green - 17) ** 2 + (blue - 37) ** 2,
    );
    const alpha = Math.max(0, Math.min(255, Math.round((backgroundDistance - 8) * 10)));

    rgba[target] = unblend(red, 4, alpha);
    rgba[target + 1] = unblend(green, 17, alpha);
    rgba[target + 2] = unblend(blue, 37, alpha);
    rgba[target + 3] = alpha;
  }

  return sharp(rgba, {
    raw: { width: info.width, height: info.height, channels: 4 },
  }).trim({ background: { r: 4, g: 17, b: 37, alpha: 0 }, threshold: 8 });
}

const markSource = await transparentLightCrop({ left: 388, top: 88, width: 218, height: 230 });
const mark = await markSource
  .resize({ height: 512, fit: "inside", kernel: sharp.kernel.lanczos3 })
  .png({ compressionLevel: 9 })
  .toBuffer();

const darkLogoSource = await transparentLightCrop({ left: 385, top: 88, width: 720, height: 190 });
const darkLogo = await darkLogoSource
  .resize({ width: 900, fit: "inside", kernel: sharp.kernel.lanczos3 })
  .png({ compressionLevel: 9 })
  .toBuffer();

const lightLogoSource = await transparentDarkCrop({ left: 92, top: 452, width: 390, height: 112 });
const lightLogo = await lightLogoSource
  .resize({ width: 900, fit: "inside", kernel: sharp.kernel.lanczos3 })
  .png({ compressionLevel: 9 })
  .toBuffer();

await Promise.all([
  writeFile(path.join(publicBrandDir, "vepna-mark.png"), mark),
  writeFile(path.join(publicBrandDir, "vepna-logo-dark.png"), darkLogo),
  writeFile(path.join(publicBrandDir, "vepna-logo-light.png"), lightLogo),
]);

async function createAppIcon(size, { maskable = false } = {}) {
  const markSize = Math.round(size * (maskable ? 0.56 : 0.62));
  const markBuffer = await sharp(mark)
    .resize({
      width: markSize,
      height: markSize,
      fit: "contain",
      background: { r: 0, g: 0, b: 0, alpha: 0 },
    })
    .toBuffer();
  const radius = maskable ? 0 : Math.round(size * 0.22);
  const background = Buffer.from(
    `<svg width="${size}" height="${size}" xmlns="http://www.w3.org/2000/svg">
      <defs><linearGradient id="b" x1="0" y1="0" x2="1" y2="1"><stop stop-color="#07172f"/><stop offset="1" stop-color="#0b2740"/></linearGradient></defs>
      <rect width="${size}" height="${size}" rx="${radius}" fill="url(#b)"/>
    </svg>`,
  );

  const pipeline = sharp(background).composite([
    { input: markBuffer, gravity: "center" },
  ]);
  if (maskable) pipeline.removeAlpha();
  return pipeline.png({ compressionLevel: 9 }).toBuffer();
}

const icon16 = await createAppIcon(16);
const icon32 = await createAppIcon(32);
const icon48 = await createAppIcon(48);
const icon192 = await createAppIcon(192);
const icon512 = await createAppIcon(512);
const iconMaskable512 = await createAppIcon(512, { maskable: true });
const appleIcon = await createAppIcon(180);

function createIco(images) {
  const headerSize = 6 + images.length * 16;
  const header = Buffer.alloc(headerSize);
  header.writeUInt16LE(0, 0);
  header.writeUInt16LE(1, 2);
  header.writeUInt16LE(images.length, 4);
  let offset = headerSize;

  images.forEach(({ size, data }, index) => {
    const entry = 6 + index * 16;
    header.writeUInt8(size >= 256 ? 0 : size, entry);
    header.writeUInt8(size >= 256 ? 0 : size, entry + 1);
    header.writeUInt8(0, entry + 2);
    header.writeUInt8(0, entry + 3);
    header.writeUInt16LE(1, entry + 4);
    header.writeUInt16LE(32, entry + 6);
    header.writeUInt32LE(data.length, entry + 8);
    header.writeUInt32LE(offset, entry + 12);
    offset += data.length;
  });

  return Buffer.concat([header, ...images.map(({ data }) => data)]);
}

await Promise.all([
  writeFile(path.join(publicBrandDir, "app-icon-192.png"), icon192),
  writeFile(path.join(publicBrandDir, "app-icon-512.png"), icon512),
  writeFile(path.join(publicBrandDir, "app-icon-maskable-512.png"), iconMaskable512),
  writeFile(path.join(appDir, "icon.png"), icon512),
  writeFile(path.join(appDir, "apple-icon.png"), appleIcon),
  writeFile(
    path.join(appDir, "favicon.ico"),
    createIco([
      { size: 16, data: icon16 },
      { size: 32, data: icon32 },
      { size: 48, data: icon48 },
    ]),
  ),
]);

async function createSocialImage(width, height) {
  const logo = await sharp(lightLogo)
    .resize({ width: Math.round(width * 0.52), fit: "inside" })
    .toBuffer();
  const background = Buffer.from(
    `<svg width="${width}" height="${height}" xmlns="http://www.w3.org/2000/svg">
      <defs>
        <radialGradient id="a" cx="75%" cy="12%" r="80%"><stop stop-color="#0f766e" stop-opacity=".55"/><stop offset="1" stop-color="#061226" stop-opacity="0"/></radialGradient>
        <linearGradient id="b" x1="0" y1="0" x2="1" y2="1"><stop stop-color="#061226"/><stop offset="1" stop-color="#0b203b"/></linearGradient>
      </defs>
      <rect width="${width}" height="${height}" fill="url(#b)"/>
      <rect width="${width}" height="${height}" fill="url(#a)"/>
      <circle cx="${width - 130}" cy="110" r="230" fill="#34d399" opacity=".08"/>
      <text x="${Math.round(width * 0.12)}" y="${Math.round(height * 0.72)}" fill="#9fb0c5" font-family="Arial, sans-serif" font-size="${Math.round(width * 0.029)}">AI platforma pro moderní vzdělávání</text>
    </svg>`,
  );

  return sharp(background)
    .composite([
      {
        input: logo,
        left: Math.round(width * 0.11),
        top: Math.round(height * 0.27),
      },
    ])
    .removeAlpha()
    .png({ compressionLevel: 9 })
    .toBuffer();
}

await Promise.all([
  writeFile(path.join(appDir, "opengraph-image.png"), await createSocialImage(1200, 630)),
  writeFile(path.join(appDir, "twitter-image.png"), await createSocialImage(1200, 600)),
]);

console.log(`Generated Vepna brand assets from ${sourcePath}`);
