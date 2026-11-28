-- couch potato's TMDB match for each movie/tv entity, in order: JSON [{id, mediaType, poster} | null]. NULL until looked up.
ALTER TABLE reels ADD COLUMN matches TEXT;
