import { defineConfig, type Plugin } from 'vite';
import { resolve } from 'path';

// Pages live in /pages but keep flat URLs (/items.html, /items.html?x=1, ...)
// in both the dev server and `vite preview`, so links elsewhere don't change.
const PAGES = ['admin', 'items', 'messages', 'notifications', 'report'];

function flatPageUrls(): Plugin {
    const re = new RegExp(`^/(${PAGES.join('|')})(?:\\.html)?(?=$|[?#])`);
    const rewrite = (req: { url?: string }, _res: unknown, next: () => void) => {
        if (req.url) req.url = req.url.replace(re, '/pages/$1.html');
        next();
    };
    return {
        name: 'flat-page-urls',
        configureServer(server) { server.middlewares.use(rewrite); },
        configurePreviewServer(server) { server.middlewares.use(rewrite); },
    };
}

export default defineConfig({
    root: '.',
    publicDir: 'public',
    plugins: [flatPageUrls()],
    build: {
        outDir: 'dist',
        emptyOutDir: true,
        sourcemap: false,
        rollupOptions: {
            input: {
                index:         resolve(__dirname, 'index.html'),
                items:         resolve(__dirname, 'pages/items.html'),
                report:        resolve(__dirname, 'pages/report.html'),
                admin:         resolve(__dirname, 'pages/admin.html'),
                messages:      resolve(__dirname, 'pages/messages.html'),
                notifications: resolve(__dirname, 'pages/notifications.html'),
            }
        }
    },
    server: {
        port: 5173,
        open: true,
        host: true
    },
    preview: {
        port: 4173,
        open: true
    }
});
