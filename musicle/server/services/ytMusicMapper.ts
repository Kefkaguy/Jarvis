// Desktop subset of Musicle's Up Next and Related mapper.
type ArtistRef = {name: string; browseId?: string};
type Track = {videoId: string; title: string; artists: ArtistRef[]};

const DURATION_REGEX = /^\d+(?::[0-5]\d)+$/;
const YEAR_REGEX = /^[12]\d{3}$/;

const NON_ARTIST_LABELS = new Set([
  'song',
  'video',
  'album',
  'single',
  'ep',
  'playlist',
]);

function extractText(value: any): string | undefined {
  if (typeof value === 'string') {
    const trimmed = value.trim();
    return trimmed && trimmed !== 'N/A' ? trimmed : undefined;
  }

  if (!value || typeof value !== 'object') return undefined;

  if (typeof value.text === 'string') {
    const trimmed = value.text.trim();
    return trimmed && trimmed !== 'N/A' ? trimmed : undefined;
  }

  if (Array.isArray(value.runs)) {
    const joined = value.runs
      .map((run: any) => (typeof run?.text === 'string' ? run.text : ''))
      .join('')
      .trim();
    return joined && joined !== 'N/A' ? joined : undefined;
  }

  if (typeof value.simpleText === 'string') {
    const trimmed = value.simpleText.trim();
    return trimmed && trimmed !== 'N/A' ? trimmed : undefined;
  }

  return undefined;
}

function isBrowseId(value: string): boolean {
  return (
    value.startsWith('MPR') ||
    value.startsWith('UC') ||
    value.startsWith('VL') ||
    value.startsWith('PL') ||
    value.startsWith('RD') ||
    value.startsWith('OLAK5uy_') ||
    value.startsWith('FEmusic_')
  );
}

function extractEndpointBrowseId(endpoint: any): string | undefined {
  const browseId = endpoint?.payload?.browseId;
  return typeof browseId === 'string' && browseId.trim() ? browseId.trim() : undefined;
}

function extractEndpointVideoId(endpoint: any): string | undefined {
  const videoId = endpoint?.payload?.videoId;
  return typeof videoId === 'string' && videoId.trim() ? videoId.trim() : undefined;
}

function extractVideoId(item: any): string | undefined {
  if (!item || typeof item !== 'object') return undefined;

  const direct = item.video_id ?? item.videoId;
  if (typeof direct === 'string' && direct.trim()) return direct.trim();

  const overlayVid =
    extractEndpointVideoId(item.overlay?.content?.endpoint) ??
    extractEndpointVideoId(item.thumbnail_overlay?.content?.endpoint);
  if (overlayVid) return overlayVid;

  const endpointVid =
    extractEndpointVideoId(item.endpoint) ??
    extractEndpointVideoId(item.on_tap) ??
    extractEndpointVideoId(item.flex_columns?.[0]?.title?.endpoint) ??
    extractEndpointVideoId(item.flex_columns?.[0]?.title?.runs?.[0]?.endpoint);
  if (endpointVid) return endpointVid;

  if (typeof item.id === 'string' && item.id.trim()) {
    const id = item.id.trim();
    if (
      item.item_type === 'song' ||
      item.item_type === 'video' ||
      item.item_type === 'non_music_track' ||
      item.type === 'PlaylistPanelVideo'
    ) {
      return id;
    }
    if (!item.item_type && !isBrowseId(id)) {
      return id;
    }
  }

  return undefined;
}

function mapArtistEntries(entries: any[]): ArtistRef[] {
  const result: ArtistRef[] = [];
  for (const entry of entries) {
    const name = extractText(entry?.name ?? entry?.text);
    if (!name) continue;
    const browseId =
      entry?.browseId ??
      entry?.channel_id ??
      extractEndpointBrowseId(entry?.endpoint);
    result.push(browseId ? { name, browseId } : { name });
  }
  return result;
}

function isSeparatorOrMetadataRun(text: string): boolean {
  const trimmed = text.trim();
  if (!trimmed) return true;
  if (/^[•·,&/]+$/.test(trimmed)) return true;
  if (NON_ARTIST_LABELS.has(trimmed.toLowerCase())) return true;
  if (DURATION_REGEX.test(trimmed) || YEAR_REGEX.test(trimmed)) return true;
  if (/\b(views|plays|songs?|tracks?|subscribers?|monthly audience)\b/i.test(trimmed)) {
    return true;
  }
  return false;
}

function extractArtistsFromRuns(runs: any[]): ArtistRef[] {
  if (!Array.isArray(runs) || runs.length === 0) return [];

  const linked = runs.filter((run) => {
    const browseId = extractEndpointBrowseId(run?.endpoint);
    return (
      browseId?.startsWith('UC') ||
      browseId?.startsWith('FEmusic_library_privately_owned_artist')
    );
  });
  if (linked.length > 0) {
    return mapArtistEntries(linked);
  }

  const unlinked: ArtistRef[] = [];
  for (const run of runs) {
    const text = extractText(run?.text);
    if (!text) continue;
    if ((text === '•' || text === '·') && unlinked.length > 0) break;
    if (isSeparatorOrMetadataRun(text)) continue;
    const browseId = extractEndpointBrowseId(run?.endpoint);
    if (browseId?.startsWith('MPR')) break;
    unlinked.push(browseId ? { name: text, browseId } : { name: text });
  }
  return unlinked;
}

function extractArtists(item: any): ArtistRef[] {
  if (!item || typeof item !== 'object') return [];

  if (Array.isArray(item.artists) && item.artists.length > 0) {
    const mapped = mapArtistEntries(item.artists);
    if (mapped.length > 0) return mapped;
  }

  if (Array.isArray(item.authors) && item.authors.length > 0) {
    const mapped = mapArtistEntries(item.authors);
    if (mapped.length > 0) return mapped;
  }

  if (item.author) {
    if (typeof item.author === 'string') {
      const name = extractText(item.author);
      if (name) return [{ name }];
    } else if (typeof item.author === 'object') {
      const mapped = mapArtistEntries([item.author]);
      if (mapped.length > 0) return mapped;
    }
  }

  const flexRuns = item.flex_columns?.[1]?.title?.runs;
  if (Array.isArray(flexRuns)) {
    const fromFlex = extractArtistsFromRuns(flexRuns);
    if (fromFlex.length > 0) return fromFlex;
  }

  const subtitleRuns = item.subtitle?.runs;
  if (Array.isArray(subtitleRuns)) {
    const fromSub = extractArtistsFromRuns(subtitleRuns);
    if (fromSub.length > 0) return fromSub;
  }

  for (const byline of [item.short_byline_text, item.long_byline_text]) {
    if (Array.isArray(byline?.runs)) {
      const fromByline = extractArtistsFromRuns(byline.runs);
      if (fromByline.length > 0) return fromByline;
    }
    const text = extractText(byline);
    if (text && !isSeparatorOrMetadataRun(text)) {
      return [{ name: text }];
    }
  }

  for (const rawField of [item.subtitle, item.flex_columns?.[1]?.title]) {
    const rawText = extractText(rawField);
    if (!rawText) continue;
    const parts = rawText
      .split(/[•·]/)
      .map((part) => part.trim())
      .filter((part) => part && !isSeparatorOrMetadataRun(part));
    if (parts.length > 0) {
      return [{ name: parts[0] }];
    }
  }

  return [];
}

function mapTrackItem(rawItem: any): Track | null {
  const item =
    rawItem?.type === 'PlaylistPanelVideoWrapper' || rawItem?.primary
      ? rawItem.primary
      : rawItem;
  if (!item || typeof item !== 'object') return null;

  const videoId = extractVideoId(item);
  if (!videoId) return null;

  const title =
    extractText(item.title) ??
    extractText(item.flex_columns?.[0]?.title) ??
    'Unknown Track';

  return {videoId, title, artists: extractArtists(item)};
}

const NON_MUSIC_RUN_LABELS = new Set(['episode', 'podcast']);

function isEpisodeOrPodcastItem(item: any): boolean {
  if (item?.item_type === 'episode' || item?.item_type === 'podcast') {
    return true;
  }

  const pageType =
    item?.endpoint?.payload?.browseEndpointContextSupportedConfigs
      ?.browseEndpointContextMusicConfig?.pageType ??
    item?.on_tap?.payload?.browseEndpointContextSupportedConfigs
      ?.browseEndpointContextMusicConfig?.pageType;
  if (
    pageType === 'MUSIC_PAGE_TYPE_PODCAST_SHOW_DETAIL_PAGE' ||
    pageType === 'MUSIC_PAGE_TYPE_PODCAST_EPISODE_DETAIL_PAGE' ||
    pageType === 'MUSIC_PAGE_TYPE_NON_MUSIC_AUDIO_TRACK_PAGE'
  ) {
    return true;
  }

  const runs = [
    ...(Array.isArray(item?.flex_columns?.[1]?.title?.runs)
      ? item.flex_columns[1].title.runs
      : []),
    ...(Array.isArray(item?.subtitle?.runs) ? item.subtitle.runs : []),
  ];
  for (const run of runs) {
    const label = extractText(run?.text)?.toLowerCase();
    if (label && NON_MUSIC_RUN_LABELS.has(label)) {
      return true;
    }
  }
  return false;
}

export function mapUpNextTracks(raw: any): Track[] {
  const contents = Array.isArray(raw?.contents)
    ? raw.contents
    : Array.isArray(raw)
      ? raw
      : [];

  const tracks: Track[] = [];
  for (const item of contents) {
    if (item?.type === 'AutomixPreviewVideo') continue;
    const mapped = mapTrackItem(item);
    if (mapped) tracks.push(mapped);
  }
  return tracks;
}

const REGIONAL_SCRIPT_REGEXES: readonly RegExp[] = [
  /[\u0900-\u0DFF]/, // Indic scripts (Devanagari, Bengali, Gurmukhi, Gujarati, Tamil, Telugu, Kannada, Malayalam)
  /[\u4E00-\u9FFF]/, // CJK Hanzi
  /[\u3040-\u30FF]/, // Japanese Hiragana/Katakana
  /[\uAC00-\uD7AF]/, // Korean Hangul
  /[\u0600-\u06FF]/, // Arabic
];

const REGIONAL_SOUNDTRACK_RE =
  /\b(?:telugu|tamil|hindi|malayalam|kannada|punjabi|bhojpuri|marathi|bollywood|tollywood|kollywood)\b/i;

function trackIdentityText(track: Track): string {
  return `${track.title} ${track.artists.map((artist) => artist.name).join(' ')}`;
}

/**
 * Filters Auto-Radio candidates relative to the seed track when the seed is present,
 * removing stray cross-script tracks (e.g., CJK or Indic items inside non-matching
 * radio mixes) and tagged regional film soundtracks that conflict with the seed.
 */
export function filterRelatedRadioTracks(
  seedVideoId: string,
  tracks: Track[],
): Track[] {
  if (tracks.length <= 1) return tracks;

  const seedTrack = tracks.find((track) => track.videoId === seedVideoId);
  if (!seedTrack) return tracks;

  const seedText = trackIdentityText(seedTrack);
  const seedHasRegionalSoundtrack = REGIONAL_SOUNDTRACK_RE.test(seedText);
  const forbiddenScripts = REGIONAL_SCRIPT_REGEXES.filter(
    (pattern, idx) =>
      !pattern.test(seedText) && !(idx === 0 && seedHasRegionalSoundtrack),
  );

  return tracks.filter((candidate) => {
    if (candidate.videoId === seedVideoId) return true;
    const candidateText = trackIdentityText(candidate);
    if (!seedHasRegionalSoundtrack && REGIONAL_SOUNDTRACK_RE.test(candidateText)) {
      return false;
    }
    return !forbiddenScripts.some((pattern) => pattern.test(candidateText));
  });
}

/**
 * Extracts related track recommendations from `client.music.getRelated(videoId)`
 * (used as a fallback when `getUpNext` throws or yields an empty queue).
 */
export function mapRelatedTracks(raw: any): Track[] {
  const sections = Array.isArray(raw?.contents)
    ? raw.contents
    : Array.isArray(raw?.sections)
      ? raw.sections
      : [];
  const tracks: Track[] = [];
  const seenIds = new Set<string>();

  for (const section of sections) {
    if (!Array.isArray(section?.contents)) continue;
    for (const item of section.contents) {
      if (!item || isEpisodeOrPodcastItem(item)) continue;
      if (['album','artist','library_artist','playlist'].includes(item.item_type)) continue;
      const page = (item.endpoint ?? item.on_tap)?.payload?.browseEndpointContextSupportedConfigs?.browseEndpointContextMusicConfig?.pageType;
      if (['MUSIC_PAGE_TYPE_ALBUM','MUSIC_PAGE_TYPE_ARTIST','MUSIC_PAGE_TYPE_USER_CHANNEL','MUSIC_PAGE_TYPE_PLAYLIST'].includes(page)) continue;
      const mapped = mapTrackItem(item);
      if (mapped && !seenIds.has(mapped.videoId)) {
        seenIds.add(mapped.videoId);
        tracks.push(mapped);
      }
    }
  }

  return tracks;
}
