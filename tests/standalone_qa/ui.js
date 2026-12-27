// Fixed synthetic fixture. Never execute commands supplied by the candidate.
const fs = require("node:fs");
const {chromium} = require("playwright-core");
const request = JSON.parse(fs.readFileSync("/work/request.json", "utf8"));
async function verify() {
    const browser = await chromium.launch({executablePath: "/usr/lib/chromium/chromium"});
    const results = [];
    try {
        for (const tc of request.cases) {
            if (tc.action !== "read heading" || !/^(page|h[1-6])$/.test(tc.input)) throw Error("Unexpected case");
            const screens = {};
            const headings = [];
            for (const [width, height] of [[1440, 900], [390, 844]]) {
                const page = await browser.newPage({viewport: {width, height}, javaScriptEnabled: false});
                await page.setContent(fs.readFileSync("/work/src/index.html", "utf8"));
                const heading = page.getByRole("heading",
                    tc.input === "page" ? {} : {level:Number(tc.input[1])});
                await heading.waitFor({state: "visible", timeout: 3000});
                headings.push(await heading.innerText());
                const shot = (await page.screenshot({type:"jpeg",quality:65})).toString("base64");
                const decoded = await page.evaluate(async bytes => {
                    const raw = Uint8Array.from(atob(bytes), ch => ch.charCodeAt(0));
                    const bitmap = await createImageBitmap(new Blob([raw], {type:"image/jpeg"}));
                    const canvas = new OffscreenCanvas(bitmap.width, bitmap.height);
                    const ctx = canvas.getContext("2d");
                    ctx.drawImage(bitmap, 0, 0);
                    const pixels = new Uint32Array(ctx.getImageData(0,0,bitmap.width,bitmap.height).data.buffer);
                    if (!pixels.some(p => p !== pixels[0])) throw Error("Blank screenshot");
                    return bitmap.width + "x" + bitmap.height;
                }, shot);
                if (decoded !== width+"x"+height) throw Error("Viewport mismatch");
                screens[decoded] = shot;
                await page.close();
            }
            results.push({id:tc.id, actual:headings.join("/"), screens, observations:headings, decoded:Object.keys(screens), status:"PASS",
                          attempts:1, assertions:2, log:"Playwright visible heading on both viewports"});
        }
        delete request.cases;
        const leftovers = browser.contexts().length;
        console.log(JSON.stringify({...request, results, leftovers, cleanup_log:"open contexts counted"}));
    } finally {
        await browser.close();
    }
}
verify().catch(error => {console.error(error);process.exitCode=1;});
