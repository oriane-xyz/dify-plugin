# Oriane for Dify

Search public Instagram, TikTok, and YouTube posts, reels, shorts, carousels, and creator profiles by spoken transcript, on-screen text, caption, hashtags, and visual similarity, or fetch posts and profiles live from Oriane.

- Website: https://www.oriane.xyz
- REST API documentation: https://connect.oriane.xyz/rest/docs
- Source repository: https://github.com/oriane-xyz/dify-plugin

## Setup

1. Install the **Oriane** plugin in Dify (requires Dify 1.9.0 or later).
2. Create an API key in your Oriane workspace at [app.oriane.xyz/billing/subscription?tab=api](https://app.oriane.xyz/billing/subscription?tab=api&utm_source=dify&utm_medium=distribution). The Free plan includes API access and 10,000 monthly credits with no credit card required.
3. Open **Tools > Oriane > Authorize** in Dify and paste your API key. Dify validates the key against `GET https://connect.oriane.xyz/rest/workspace`.

## Connection requirements

The Dify plugin runtime requires outbound HTTPS access to `https://connect.oriane.xyz/rest`. All requests authenticate with `Authorization: Bearer <API key>`.

## Usage

Add any Oriane tool to a Dify Workflow, Chatflow, or Agent:

| Tool | Endpoint | Description |
| --- | --- | --- |
| `search_contents` | `POST /contents/search` | Search indexed Instagram, TikTok, and YouTube posts by spoken words, on-screen text, caption, hashtags, author handle, visual asset ID, date range, and view count. |
| `search_profiles` | `POST /profiles/search` | Search indexed creator and brand accounts by bio, display name, handle, platform, follower range, and verification status. |
| `create_asset` | `POST /assets` | Create a visual search asset from a text description or public HTTPS image URL to pass into `search_contents`. |
| `acquire_contents` | `POST /contents/acquire` | Fetch specific posts or the latest posts of public accounts live from Instagram, TikTok, or YouTube. |
| `acquire_profiles` | `POST /profiles/acquire` | Fetch public creator or brand accounts live by handle from Instagram, TikTok, or YouTube. |

### Example workflow

1. Call `search_contents` with `query="skincare routine"`, `platform="tiktok"`, `min_views=50000`, and `limit=10` to find matching videos across transcripts, on-screen text, and captions.
2. For visual search, call `create_asset` with a product image URL or scene description, then pass the returned `asset_id` to `search_contents` as `visual_asset_id`.
3. Call `search_profiles` with `bio_query="skincare"` and `min_followers=10000` to find relevant creators.
