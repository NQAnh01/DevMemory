// Fixed synthetic fixture. Never execute commands supplied by the candidate.
const fs = require("node:fs");
const {chromium} = require("playwright-core");
const request = JSON.parse(fs.readFileSync("/work/request.json", "utf8"));
async function compile(component) {
    const compiler = require("@vue/compiler-sfc");
    const path = require("node:path").posix;
    const inputs = new Set(request.paths);
    const styles = [];
    // Only the driver's resolver runs in Node. No project plugins or build configuration.
    const result = await require("esbuild").build({
        entryPoints:[component], write:false, bundle:true, platform:"browser",
        format:"iife", globalName:"Component", target:"es2020",
        plugins:[{name:"fixture", setup(build) {
            build.onResolve({filter:/.*/}, args => {
                if (args.path === "vue") return {path:"vue", external:true};
                if (args.kind !== "entry-point" && !args.path.startsWith("./") &&
                    !args.path.startsWith("../") && !args.path.startsWith("@/")) throw Error("Unsupported import");
                const base = args.path.startsWith("@/") ? "resources/js/" + args.path.slice(2) :
                    path.join(path.dirname(args.importer), args.path);
                const matches = [base,base+".js",base+".ts",base+".vue",base+"/index.js"]
                    .filter(p => inputs.has(p) && /\.(vue|js|ts)$/.test(p));
                if (matches.length !== 1) throw Error("Missing or ambiguous declared input: " + base);
                return {path:matches[0],namespace:"approved"};
            });
            build.onLoad({filter:/.*/, namespace:"approved"}, args => {
                const raw = fs.readFileSync("/work/src/"+args.path,"utf8");
                if (!args.path.endsWith(".vue")) return {contents:raw,loader:args.path.endsWith(".ts")?"ts":"js"};
                const {descriptor:d, errors} = compiler.parse(raw,{filename:args.path});
                if (errors.length || d.customBlocks.length || !d.template || d.template.lang ||
                    d.template.src || d.script?.src || d.scriptSetup?.src) throw Error("Unsupported Vue fixture");
                const id = require("node:crypto").createHash("sha256").update(args.path).digest("hex").slice(0,12);
                const lang = d.scriptSetup?.lang || d.script?.lang || "js";
                if (!["js","ts"].includes(lang)) throw Error("Unsupported script");
                const script = d.script || d.scriptSetup ?
                    compiler.compileScript(d,{id,genDefaultAs:"__sfc"}) : {content:"const __sfc = {};"};
                const scoped = d.styles.some(style => style.scoped);
                for (const style of d.styles) {
                    if (style.src || style.module || (style.lang && style.lang !== "css")) throw Error("Unsupported style");
                    const css = compiler.compileStyle({source:style.content,filename:args.path,
                        scoped:style.scoped,id:"data-v-"+id});
                    if (css.errors.length) throw Error("CSS compile failure");
                    styles.push(css.code);
                }
                const view = compiler.compileTemplate({source:d.template.content,id,scoped,
                    filename:args.path, compilerOptions:{bindingMetadata:script.bindings}});
                if (view.errors.length) throw Error("Template compile failure");
                const scope = scoped ? '__sfc.__scopeId="data-v-'+id+'";' : "";
                return {loader:lang,contents:script.content+"\n"+view.code+
                    "\n__sfc.render=render;"+scope+"export default __sfc;"};
            });
        }}]
    });
    return {code:result.outputFiles[0].text,css:styles.join("\n")};
}
async function verify() {
    const browser = await chromium.launch({executablePath: "/usr/lib/chromium/chromium"});
    const results = [];
    try {
        for (const tc of request.cases) {
            const vue = tc.action === "vue" ? JSON.parse(tc.input) : null;
            const script = vue && await compile(vue.component);
            if (!vue && (tc.action !== "read heading" || !/^(page|h[1-6])$/.test(tc.input))) throw Error("Unexpected case");
            const screens = {};
            const headings = [];
            for (const [width, height] of [[1440, 900], [390, 844]]) {
                const page = await browser.newPage({viewport: {width, height}, javaScriptEnabled: !!vue});
                if (vue) {
                    await page.route("**/*", route => route.abort());
                    await page.setContent('<div id="app"></div>');
                    if (script.css) await page.addStyleTag({content:script.css});
                    await page.addScriptTag({path:"/node_modules/vue/dist/vue.global.prod.js"});
                    await page.addScriptTag({content:
                        'const require = name => { if(name==="vue") return Vue; throw Error(name); };' +
                        script.code + ';Vue.createApp(Component.default).mount("#app");'});
                    for (const id of vue.click) await page.getByTestId(id).click({timeout:3000});
                } else await page.setContent(fs.readFileSync("/work/src/index.html", "utf8"));
                const heading = vue ? page.getByTestId(vue.observe) : page.getByRole("heading",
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
                          attempts:1, assertions:2, log:vue ? "Vue interactions on both viewports" : "Playwright visible heading on both viewports"});
        }
        delete request.cases;
        const leftovers = browser.contexts().length;
        console.log(JSON.stringify({...request, results, leftovers, cleanup_log:"open contexts counted"}));
    } finally {
        await browser.close();
    }
}
verify().catch(error => {console.error(error);process.exitCode=1;});
