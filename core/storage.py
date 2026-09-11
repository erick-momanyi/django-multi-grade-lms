"""Static files storage for production.

Hashed filenames matter here: nginx serves /static/ with `expires 30d`, so
without a hash in the name an updated stylesheet would not reach anyone for a
month. That means ManifestStaticFilesStorage.

The catch is that the bundled theme's CSS references assets it never shipped -
legacy .eot/.woff/.svg font fallbacks beside the .ttf that does exist, and a
handful of decorative backgrounds for demo pages. Django's post-processing
rewrites every url() it finds and raises on the first one it cannot resolve,
which would fail collectstatic and block the deploy over files nothing uses.

So: keep the hashing, and let an unresolvable reference through untouched
rather than aborting. The reference stays exactly as the vendor wrote it and
404s in the browser as it already did; everything resolvable is still hashed.
"""
import logging

from whitenoise.storage import CompressedManifestStaticFilesStorage

logger = logging.getLogger(__name__)


class ForgivingManifestStaticFilesStorage(CompressedManifestStaticFilesStorage):
    # A template asking for something absent should render a plain path rather
    # than raise at request time.
    manifest_strict = False

    def post_process(self, paths, dry_run=False, **options):
        skipped = []

        for name, hashed_name, processed in super().post_process(paths, dry_run, **options):
            if isinstance(processed, Exception) and 'could not be found' in str(processed):
                skipped.append(name)
                processed = False
            yield name, hashed_name, processed

        if skipped:
            logger.warning(
                'collectstatic: left %d file(s) unhashed because they reference '
                'assets that are not present: %s',
                len(skipped), ', '.join(sorted(set(skipped))),
            )
