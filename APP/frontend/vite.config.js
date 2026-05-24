import { defineConfig } from 'vite';
import react from '@vitejs/plugin-react';
var apiTarget = 'http://localhost:5000';
var streamTarget = 'http://localhost:8080';
export default defineConfig({
    plugins: [react()],
    server: {
        port: 3000,
        proxy: {
            '/api': {
                target: apiTarget,
                changeOrigin: true,
            },
            '/stream': {
                target: streamTarget,
                changeOrigin: true,
            },
        },
    },
});
