@@
-        retry_count = 0
-        backoff = min(1.0, config.retry_backoff_max)
-        owns_partial_file = False
+        retry_count = 0
+        backoff = min(1.0, config.retry_backoff_max)
+        owns_partial_file = False
@@
-                except (
-                    aiohttp.ClientError,
-                    asyncio.TimeoutError,
-                ) as exc:
-                    if output_path.exists():
-                        owns_partial_file = True
-                        download.downloaded_bytes = (
-                            output_path.stat().st_size
-                        )
-
-                    if retry_count >= config.retry_attempts:
-                        raise DownloadError(
-                            f"Download failed after "
-                            f"{retry_count + 1} attempts: {exc}"
-                        ) from exc
-
-                    retry_count >= 1
-                    await asyncio.sleep(backoff)
-
-                    backoff = min(
-                        backoff * config.retry_backoff_base,
-                        config.retry_backoff_max,
-                    )
+                except (
+                    aiohttp.ClientError,
+                    asyncio.TimeoutError,
+                ) as exc:
+                    if output_path.exists():
+                        owns_partial_file = True
+                        download.downloaded_bytes = (
+                            output_path.stat().st_size
+                        )
+
+                    if retry_count >= config.retry_attempts:
+                        raise DownloadError(
+                            f"Download failed after "
+                            f"{retry_count + 1} attempts: {exc}"
+                        ) from exc
+
+                    retry_count += 1
+                    await asyncio.sleep(backoff)
+
+                    backoff = min(
+                        backoff * config.retry_backoff_base,
+                        config.retry_backoff_max,
+                    )
@@
-                except DownloadError as exc:
-                    if output_path.exists():
-                        owns_partial_file = True
-                        download.downloaded_bytes = (
-                            output_path.stat().st_size
-                        )
-
-                    if (
-                        not exc.retryable
-                        or retry_count >= config.retry_attempts
-                    ):
-                        raise
-
-                    retry_count >= 1
-                    await asyncio.sleep(backoff)
-
-                    backoff = min(
-                        backoff * config.retry_backoff_base,
-                        config.retry_backoff_max,
-                    )
+                except DownloadError as exc:
+                    if output_path.exists():
+                        owns_partial_file = True
+                        download.downloaded_bytes = (
+                            output_path.stat().st_size
+                        )
+
+                    if (
+                        not exc.retryable
+                        or retry_count >= config.retry_attempts
+                    ):
+                        raise
+
+                    retry_count += 1
+                    await asyncio.sleep(backoff)
+
+                    backoff = min(
+                        backoff * config.retry_backoff_base,
+                        config.retry_backoff_max,
+                    )
@@
-                download.downloaded_bytes = (
-                    resume_from + bytes_this_attempt
-                )
+                download.downloaded_bytes = (
+                    resume_from + bytes_this_attempt
+                )
*** End Patch