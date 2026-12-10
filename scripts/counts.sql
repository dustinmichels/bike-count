-- Hand counts per clip and count line, one column per class. Run: mise run counts
-- Only lines marked done (or, for clips without lines, clips marked done); a done line with no
-- counts shows a row of zeros.
ATTACH 'data/hand_counts.sqlite' AS hc (TYPE sqlite, READ_ONLY);

PIVOT (
  WITH done AS (
    SELECT file, gate FROM hc.lines_done
    UNION ALL
    SELECT file, NULL FROM hc.clips c
    WHERE done = 1 AND NOT EXISTS (SELECT 1 FROM hc.lines_done d WHERE d.file = c.file)
  )
  SELECT m.split, parse_filename(m.file) AS clip, d.gate, e.cls
  FROM 'vid_samples/manifest.csv' m
  JOIN done d ON d.file = m.file
  LEFT JOIN hc.events e ON e.file = d.file AND e.gate IS NOT DISTINCT FROM d.gate
)
ON cls IN ('cyclist', 'pedestrian', 'car', 'motorcycle', 'bus', 'truck')
USING count(*)
GROUP BY split, clip, gate
ORDER BY split, clip, gate;
