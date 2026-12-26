// Run with Node 22+ and @oai/artifact-tool. Each slide contains one 2560x1440 PDF raster.
// Use the actual image frames and speaker note locations from the existing ZJU deck.
import { createRequire } from "node:module";
import { pathToFileURL } from "node:url";
import path from "node:path";
import fs from "node:fs/promises";
const require = createRequire(import.meta.url);
const { Presentation, PresentationFile, FileBlob } = await import(pathToFileURL(require.resolve("@oai/artifact-tool")).href);
const [source, dir, target, template] = process.argv.slice(2);
const { slides } = JSON.parse(await fs.readFile(source, "utf-8"));
const deck = template ? await PresentationFile.importPptx(await FileBlob.load(template)) :
  Presentation.create({slideSize:{width:1280,height:720}});
if (deck.slides.items.length > slides.length) throw Error("The source has additional pages. Review them before rebuilding.");
if (template) {
  for (const slide of deck.slides.items) {
    if (slide.images.items.length !== 1 || slide.shapes.items.length) throw Error("This template must be the image-only deck.");
  }
}
while (deck.slides.items.length < slides.length) {
  if (deck.slides.items.length && template) {
    deck.slides.items.at(-1).duplicate();
  } else {
    deck.slides.add();
  }
}
for (const [i, spec] of slides.entries()) {
  const slide = deck.slides.items[i];
  const bytes = await fs.readFile(path.join(dir, String(i+1).padStart(2,"0")+".png"));
  const replacement = {blob:bytes.buffer.slice(bytes.byteOffset,bytes.byteOffset+bytes.byteLength),
    contentType:"image/png",alt:spec.title};
  if (template) {
    const img=slide.images.items[0];
    const frame=img.frame, crop=img.crop, fit=img.fit;
    img.replace(replacement);
    img.frame=frame;img.crop=crop;img.fit=fit;img.name=spec.title;
  } else {
    slide.images.add({...replacement,fit:"contain", position:{left:0,top:0,width:1280,height:720}});
  }
  slide.speakerNotes.text = spec.speech;
  slide.speakerNotes.setVisible(true);
}
const file=await PresentationFile.exportPptx(deck);
await file.save(target);
