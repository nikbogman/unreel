# Product

<!-- impeccable:product-schema 1 -->

## Platform

web

## Stack

Installable PWA in plain TypeScript, HTML and CSS (no framework) on Cloudflare Pages with D1 (`web/`). Scraping and extraction: the Python worker in this repo (Playwright, Gemini), run by hive's bee on a home machine; the two meet through hive-jobs.

## Users

The owner and a few invited friends. Each shares Instagram reels from their phone (Android share sheet into the installed PWA) and later comes back to find what a reel said: a recipe to cook tonight, a movie to watch, a concept to remember.

## Product Purpose

Unreel turns any Instagram reel or post into usable text. It reads the video (speech, on-screen text, visuals), the caption and the top comments, and returns a category, a short summary, the full content as markdown (a recipe with ingredients and steps, an explained tech concept, a list of picks) and the named things in it (movies, shows, songs, books, products, places, people). Success: a shared reel becomes something you can act on without rewatching it.

## Positioning

It extracts the content from the video itself, not just the caption, so reels whose substance is only spoken or shown on screen still come out as text.

## Operating Context

- Sharing happens on Android from inside Instagram; the share must be one tap and return immediately. Processing is asynchronous (seconds to a minute), so items are visibly queued, running, done or failed.
- Reading happens later, often on a phone in a kitchen or on a couch: recipes must be readable at arm's length while cooking.
- Categories at launch: recipe, movie, tech. The backend also returns music, product, place, other.
- Each fact can carry where it came from (caption, comments, audio, on-screen text, visual); estimated quantities are marked as estimated.

## Capabilities and Constraints

- API: share or add a reel by URL, list all reels, open one, retry a failed one. Status comes from polling hive-jobs; there is no webhook.
- Small invite-only group: simple accounts, no public sign-up, no marketing site.
- Mobile first; desktop web works but is secondary.
- Auth: one invite code per person (no sign-up). Items are shared: everyone sees the grid, with who added each reel.

## Brand Commitments

- Name: Unreel.
- Binding visual constraints from the owner: flat surfaces with no drop shadows; corner radius medium (about 8–12px), never sharp and never pill-round.

## Evidence on Hand

No real extraction outputs yet; no logo or assets. Designs must not invent usage stats or testimonials.

## Product Principles

1. Sharing is one tap; the app never makes you wait at share time.
2. The content is the product: a recipe or concept reads as a clean document, not a social card.
3. Show where information came from and what was guessed.
4. Personal tool for a few people: no growth mechanics, no feeds of strangers.
