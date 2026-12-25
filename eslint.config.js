// Few rules on purpose. The type checker finds names that don't exist and values that may be missing.
import js from "@eslint/js";

export default [
  { ignores: ["**/.venv/"] },
  js.configs.recommended,
  {
    rules: {
      "no-undef": "off", // the type checker does that, and it knows the browser
      eqeqeq: "error",
      "no-var": "error",
      "prefer-const": "error",
      "no-restricted-properties": ["error", ...["innerHTML", "outerHTML", "insertAdjacentHTML"].map((property) => ({ property, message: "Set text, never HTML: an answer could hold code." }))],
      "no-restricted-syntax": ["error", { selector: "ExportDefaultDeclaration", message: "Give it a name." }],
    },
  },
  { files: ["*.config.js"], rules: { "no-restricted-syntax": "off" } },
  { files: ["web/static/*.js"], rules: { "no-console": "error" } },
];
