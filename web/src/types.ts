// Shared by the Worker and the page (type-only on the page side).

export type Category = "recipe" | "movie" | "music" | "tech" | "product" | "place" | "other";
export type Status = "queued" | "running" | "done" | "failed";

export interface Entity {
  type: "movie" | "tv" | "music" | "book" | "product" | "place" | "person" | "other";
  name: string;
  year: number | null;
  creator: string | null;
  match?: Match | null; // films and shows only, once couch potato has looked them up
}

// The title in couch potato (TMDB). poster is a TMDB image path.
export interface Match {
  id: number;
  mediaType: "movie" | "tv";
  poster: string | null;
}

// What the scrape Job returns (worker.py): the extraction plus a little metadata.
export interface Result {
  category: Category;
  summary: string;
  markdown: string;
  entities: Entity[];
  sources: string[];
  thumb: string | null; // data: URI of the cover, small enough for hive-jobs' 64 KB
  duration: number | null; // seconds, for videos
}

// A reel as the API returns it. The list leaves out markdown, entities and sources.
export interface Reel {
  id: string;
  url: string;
  sharedBy: string;
  mine: boolean;
  status: Status;
  error: string | null;
  createdAt: number;
  title: string | null;
  category: Category | null;
  summary: string | null;
  duration: number | null;
  count: number; // movies and shows named, for "Movies · 10"
  thumb: boolean; // served at /api/reels/<id>/thumb
  markdown?: string;
  entities?: Entity[];
  sources?: string[];
}
