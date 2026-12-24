# ADR 0003: DRM later, with a license-only provider, once recorded courses pay for it

- **Status:** accepted; the owner confirms the provider and the budget before anything is bought
- **Date:** 2026-12-24
- **Ticket:** #158 (part of #157)

## Context
Digital rights management (DRM) is the only way for a website to make a video black in screen recordings. It needs three systems: Widevine (Google), FairPlay (Apple) and PlayReady (Microsoft). All of them need a license server, which we would rent.

Our videos are encoded by our own pipeline and stay in our own storage (Cloudflare R2), which charges nothing for delivery (#13, #14).

**DRM protects less than people expect.** Whether the picture turns black is decided by the browser and the computer, not by the provider:

| Where | Recording shows black |
| --- | --- |
| Safari on Mac, iPhone and iPad (FairPlay) | Usually |
| Edge on Windows (PlayReady) | Usually |
| Chrome on Android (Widevine) | On certified devices with hardware protection |
| Chrome and Firefox on computers (Widevine) | Not reliably. Axinom reports that Chrome on a Mac blocks recording, but not with hardware acceleration switched off, and that Firefox does not block it |

A camera pointed at the screen defeats every system.

## Decision
1. **No DRM at launch.** Encrypted HLS, short-lived addresses, the device limit and the invisible watermark (#165) protect recordings until then.
2. **Our own apps come first** (#162, #167). They block or notice recording on every platform we support and need no license fees. The most valuable courses can be "app only" (#170).
3. **When the trigger is met, use EZDRM's "Universal Complete" plan**, a license-only service. Videos stay in R2, the pipeline stays ours, and changing provider later means changing the key and license address, not moving the library.
4. **The trigger** is all three together:
   - recorded courses have earned at least **$3,000 a month for three months in a row**, ten times the plan's price (the 10× rule);
   - the apps are live, and enough students still need the website for paid recordings;
   - leaks of web recordings were actually found, or a customer asks for DRM in a contract.

## Prices
Read on the providers' own pages on 2026-12-24, before tax.

| Provider | Fixed | Licenses | Systems | Where videos live |
| --- | --- | --- | --- | --- |
| **EZDRM Universal Complete** | $299.99 a month, $199.99 setup | 20,000 a month included; more by quote | Widevine, FairPlay and PlayReady expected; the page names systems only for its other plans | Expected to stay with us (license service) |
| Mux | $100 a month | $0.003 each | Widevine, FairPlay, PlayReady | Must move to Mux; hosting and delivery are extra |
| Bunny Stream Enterprise DRM | $99 a month per library | $0.005 each up to 20,000 | Widevine, FairPlay | Bunny library; delivery $0.06 per GB in the Middle East and Africa |

DoveRunner, Axinom and BuyDRM price by quote. VdoCipher includes DRM in yearly plans, but its price page could not be read, and videos would move to it.

**Example: 10,000 views a month, one license and 1 GB each** (an assumption: about one hour at 720p).

| Provider | Per month |
| --- | --- |
| EZDRM, videos in R2 | $300 |
| Mux | $130, plus Mux hosting and delivery |
| Bunny | $99 + $50 + $600 delivery = $749 |

The lowest monthly fee is therefore not the lowest cost for viewers in our region.

## Alternatives considered
- **Mux or Bunny:** cheaper to start and less to build, but the library moves to them, delivery is charged by use, and our watermark variants (#165) would have to fit their pipeline.
- **DRM at launch:** at least $3,800 in the first year for protection that is weakest in Chrome on computers.
- **Running our own license server:** needs contracts and certification with each vendor. Not realistic for our size.

## Before buying
Ask EZDRM in writing, because its page does not say:
- that Universal Complete covers all three systems, and videos can stay in R2;
- the price above 20,000 licenses, and how a license is counted for a lesson with several qualities;
- that it accepts a business in Egypt and how it is paid.

FairPlay also needs an Apple Developer Program membership. The Account Holder must request it, and Apple approves only teams that provide a streaming service to consumers, so allow time for that.

## Consequences
- The website cannot block screen recording until the trigger is met. Sales pages and terms must not promise it.
- The pipeline must change when DRM arrives: today's HLS uses AES-128, and DRM needs CMAF segments with common encryption. #160 and #161 wait for this trigger.
- Prices change. Check this record again before buying, and at the latest in December 2027.

## Sources
- [EZDRM prices](https://www.ezdrm.com/service-pricing)
- [Mux DRM guide](https://www.mux.com/docs/guides/protect-videos-with-drm)
- [Bunny Stream prices](https://bunny.net/docs/stream/pricing.md) and [Enterprise DRM](https://bunny.net/docs/stream/mediacage-enterprise.md)
- [Axinom on DRM and screen recording](https://docs.axinom.com/services/drm/technical-articles/drm-protection-and-screen-recording/)
- [Apple FairPlay Streaming](https://developer.apple.com/streaming/fps/)
- [Dolby on preventing screen recording](https://docs.optiview.dolby.com/theoplayer/faq/how-to-prevent-screen-recording)
