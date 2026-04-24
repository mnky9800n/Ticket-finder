'use strict';

function esc(str) {
  if (!str) return '';
  return String(str)
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;');
}

function fmtDate(iso) {
  if (!iso) return 'Date TBD';
  try {
    return new Date(iso).toLocaleString('en-US', {
      weekday: 'short', month: 'short', day: 'numeric',
      hour: 'numeric', minute: '2-digit',
    });
  } catch { return iso; }
}

function showBanner(containerId, msg, type = 'success') {
  const el = document.getElementById(containerId);
  if (!el) return;
  el.innerHTML = `<div class="banner banner-${type}">${esc(msg)}</div>`;
}

// ── Dashboard ─────────────────────────────────────────────────────────────

async function initDashboard() {
  const qp = new URLSearchParams(location.search);

  let user;
  try {
    const res = await fetch('/api/me');
    if (res.status === 401) {
      document.getElementById('loading').style.display = 'none';
      document.getElementById('not-authed').style.display = 'flex';
      return;
    }
    user = await res.json();
  } catch {
    document.getElementById('loading').textContent = 'Failed to load — please refresh.';
    return;
  }

  document.getElementById('loading').style.display = 'none';
  document.getElementById('dash').style.display = 'block';

  // Nav
  document.getElementById('nav-email').textContent = user.email;

  // Location
  document.getElementById('location-line').textContent =
    '📍 Showing shows near ' + user.location;

  // Alert banner
  if (qp.get('connected') === 'true') {
    showBanner('alert-area', '✓ Spotify connected! Fetching your artists…', 'success');
  } else if (qp.get('error')) {
    const msgs = {
      spotify_denied: 'Spotify authorisation was denied. Try connecting again.',
      spotify_failed: 'Spotify connection failed. Please try again.',
    };
    showBanner('alert-area', msgs[qp.get('error')] || 'An error occurred.', 'error');
  }

  // Spotify widget
  const widget = document.getElementById('spotify-widget');
  if (user.spotify_connected) {
    widget.innerHTML = `<div class="spotify-connected-pill">✓ Spotify Connected</div>`;
  } else {
    widget.innerHTML = `
      <a href="/auth/spotify" class="btn btn-green">
        <svg width="18" height="18" viewBox="0 0 24 24" fill="currentColor" aria-hidden="true">
          <path d="M12 0C5.4 0 0 5.4 0 12s5.4 12 12 12 12-5.4 12-12S18.66 0 12 0zm5.521
            17.34c-.24.359-.66.48-1.021.24-2.82-1.74-6.36-2.101-10.561-1.141-.418.122-.779-.179
            -.899-.539-.12-.421.18-.78.54-.9 4.56-1.021 8.52-.6 11.64 1.32.42.18.479.659.301
            1.02zm1.44-3.3c-.301.42-.841.6-1.262.3-3.239-1.98-8.159-2.58-11.939-1.38-.479.12
            -1.02-.12-1.14-.6-.12-.48.12-1.021.6-1.141C9.6 9.9 15 10.561 18.72 12.84c.361.181
            .54.78.241 1.2zm.12-3.36C15.24 8.4 8.82 8.16 5.16 9.301c-.6.179-1.2-.181-1.38-.721
            -.18-.601.18-1.2.72-1.381 4.26-1.26 11.28-1.02 15.721 1.621.539.3.719 1.02.419
            1.56-.299.421-1.02.599-1.559.3z"/>
        </svg>
        Connect Spotify
      </a>`;
  }

  // Artists
  const artistWrap = document.getElementById('artists-wrap');
  const badge = document.getElementById('artist-badge');
  if (user.artists && user.artists.length) {
    badge.textContent = user.artists.length + ' artists';
    artistWrap.innerHTML = user.artists
      .map(a => `<span class="chip">${esc(a.name)}</span>`)
      .join('');
  } else {
    badge.textContent = '0';
    artistWrap.innerHTML = `<div class="empty-state">
      <span class="feat-icon">🎵</span>
      <p>${user.spotify_connected ? 'Fetching your artists…' : 'Connect Spotify to see your artists'}</p>
    </div>`;
  }

  // Events
  if (user.spotify_connected && user.artists.length) {
    loadEvents();
  } else {
    document.getElementById('events-wrap').innerHTML = `<div class="empty-state">
      <span class="feat-icon">🎟️</span>
      <p>Connect Spotify to discover upcoming shows</p>
    </div>`;
  }

  // Buttons
  document.getElementById('refresh-btn').addEventListener('click', loadEvents);

  document.getElementById('digest-btn').addEventListener('click', async () => {
    const btn = document.getElementById('digest-btn');
    btn.disabled = true;
    btn.textContent = 'Sending…';
    try {
      const res = await fetch('/api/trigger-digest', { method: 'POST' });
      const data = await res.json();
      showBanner('alert-area', res.ok ? '✓ ' + data.message : data.detail || 'Failed', res.ok ? 'success' : 'error');
    } catch {
      showBanner('alert-area', 'Network error — try again', 'error');
    } finally {
      btn.disabled = false;
      btn.textContent = "Send Me Today's Digest";
    }
  });

  document.getElementById('unsub-btn').addEventListener('click', async () => {
    if (!confirm('Unsubscribe from weekly concert emails?')) return;
    await fetch('/api/unsubscribe', { method: 'DELETE' });
    window.location.href = '/';
  });
}

async function loadEvents() {
  const wrap = document.getElementById('events-wrap');
  wrap.innerHTML = `<div class="empty-state"><p>Searching Ticketmaster…</p></div>`;
  try {
    const res = await fetch('/api/events');
    const data = await res.json();
    if (!res.ok) {
      wrap.innerHTML = `<div class="empty-state"><p>${esc(data.detail || 'Error loading events')}</p></div>`;
      return;
    }
    if (!data.events || !data.events.length) {
      wrap.innerHTML = `<div class="empty-state">
        <span class="feat-icon">😔</span>
        <p>No upcoming shows found near you in the next 30 days.</p>
        <small>Searched ${data.artists_searched || 0} artists from your Spotify</small>
      </div>`;
      return;
    }
    wrap.innerHTML = data.events.map(ev => `
      <div class="event-item">
        <div class="event-artist">${esc(ev.artist)}</div>
        <div class="event-name">${esc(ev.name)}</div>
        <div class="event-meta">
          ${esc(ev.venue_name || 'TBD')}${ev.venue_city ? ', ' + esc(ev.venue_city) : ''}
          &bull; ${fmtDate(ev.date)}
        </div>
        ${ev.url ? `<a href="${esc(ev.url)}" target="_blank" rel="noopener noreferrer" class="event-link">Get Tickets →</a>` : ''}
      </div>`).join('');
  } catch {
    wrap.innerHTML = `<div class="empty-state"><p>Failed to load events — try again later.</p></div>`;
  }
}
