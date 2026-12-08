import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";
import { ruiPlugin } from "./server/ruiPlugin.ts";

export default defineConfig({
  plugins: [react(), ruiPlugin()],
  server: { port: 5173, strictPort: false, host: "127.0.0.1" },
});
