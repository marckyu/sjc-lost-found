const CACHE_NAME = 'sjc-lost-found-v6';
const urlsToCache = [
    '/',
    '/index.html',
    '/items.html',
    '/report.html',
    '/admin.html',
    '/messages.html',
    '/notifications.html',
    '/index.css',
    '/home.css',
    '/items.css',
    '/report.css',
    '/admin.css',
    '/messages.css',
    '/notifications.css',
    '/manifest.json',
    '/sjc-logo.png',
    '/sjc-logo-192.png',
    '/sjc-logo-512.png',
    '/saintjude.jpg'
];

self.addEventListener('install', (event) => {
    self.skipWaiting();
    event.waitUntil(
        caches.open(CACHE_NAME)
            .then((cache) => {
                return Promise.all(
                    urlsToCache.map(url => {
                        return cache.add(url).catch(err => {
                            console.log('Failed to cache:', url, err);
                        });
                    })
                );
            })
    );
});

self.addEventListener('activate', (event) => {
    event.waitUntil(
        caches.keys().then((cacheNames) => {
            return Promise.all(
                cacheNames.map((name) => {
                    if (name !== CACHE_NAME) {
                        return caches.delete(name);
                    }
                })
            );
        }).then(() => self.clients.claim())
    );
});

self.addEventListener('fetch', (event) => {
    if (event.request.method !== 'GET') return;

    const url = new URL(event.request.url);

    if (url.pathname.startsWith('/api/')) return;
    if (url.pathname.startsWith('/_/')) return;
    if (url.pathname.startsWith('/src/')) return;


    event.respondWith(
        caches.match(event.request).then((cached) => {
            if (cached) return cached;

            return fetch(event.request).then((response) => {
                if (!response || response.status !== 200 || response.type === 'opaque') {
                    return response;
                }

                const responseClone = response.clone();
                caches.open(CACHE_NAME).then((cache) => {
                    cache.put(event.request, responseClone);
                });

                return response;
            }).catch(() => {
                if (event.request.mode === 'navigate') {
                    // Ignore ?q= / ?category= so linked pages still open offline.
                    return caches.match(event.request, { ignoreSearch: true })
                        .then((page) => page || caches.match('/index.html'));
                }
                return Response.error();
            });
        })
    );
});