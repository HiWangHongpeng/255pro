// 只检查语法，不解析 Garmin API 或设备能力。
const fs = require("node:fs");
const { parsers } = require("../build/parser/node_modules/@markw65/prettier-plugin-monkeyc");
for (const file of process.argv.slice(2)) {
    try {
        const tree = parsers.monkeyc.parse(fs.readFileSync(file, "utf8"), {});
        if (tree.type !== "Program") throw new Error("未生成程序语法树");
        console.log("通过", file);
    } catch (error) {
        console.error(file, error.location?.start, error.message);
        process.exitCode = 1;
    }
}
