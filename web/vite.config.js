export default {
  server: { port: 5173, proxy: { "/api": "http://127.0.0.1:8600" } },
  build: { target: "es2022", chunkSizeWarningLimit: 900, rollupOptions: { input: { main: "index.html", upload: "upload.html" } } },
};
