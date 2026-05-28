# Issue

News sentiment inference crashes or drops samples when a news title is empty.

Fix the sentiment input builder so empty-title samples are still kept. Use the project history and experiment notes before deciding the fallback behavior.
