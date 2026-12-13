package org.sitwell.companion;

import java.util.ArrayList;
import java.util.Comparator;
import java.util.List;

/** Local ranking from the user's check-in, interests, time and past choices. */
final class BreakSuggestions {
    enum Mood {
        TIRED("有点累"), RESTLESS("有点烦"), OK("还好");
        final String label;
        Mood(String label) { this.label = label; }
    }

    enum Interest {
        WALK("走动"), MUSIC("音乐"), OBSERVE("观察与摄影"), QUIET("安静放松");
        final String label;
        Interest(String label) { this.label = label; }
    }

    enum Option {
        WALK("走一小圈", Interest.WALK, 2, Mood.RESTLESS,
                "在安全、熟悉的地方慢慢走一圈。留意脚步，时间到后回到座位。"),
        QUIET("给眼睛放个假", Interest.QUIET, 2, Mood.TIRED,
                "放下手机，看看远处，松一松肩膀。按自己舒服的节奏呼吸。"),
        MUSIC("听听周围的节奏", Interest.MUSIC, 2, Mood.RESTLESS,
                "留意周围的声音，选一种声音听一会儿。也可以在心里回想一段喜欢的旋律。"),
        LIGHT("寻找一处光影", Interest.OBSERVE, 3, Mood.OK,
                "在附近找一处吸引你的光影或颜色。看看它的变化，愿意的话拍一张留作记录。"),
        STRETCH("活动一下肩背", Interest.WALK, 3, Mood.TIRED,
                "如果方便，站起来轻轻转动肩膀。动作以舒服为准，随时可以停下。");

        final String title;
        final Interest interest;
        final int minutes;
        final Mood fit;
        final String guide;

        Option(String title, Interest interest, int minutes, Mood fit, String guide) {
            this.title = title;
            this.interest = interest;
            this.minutes = minutes;
            this.fit = fit;
            this.guide = guide;
        }
    }

    static final class History {
        final int attempts;
        final int total;
        History(int attempts, int total) {
            this.attempts = attempts;
            this.total = total;
        }
    }

    interface Feedback {
        History lookup(Mood mood, Option option);
    }

    static final class Pick {
        final Option option;
        final int score;
        final String reason;

        Pick(Option option, int score, String reason) {
            this.option = option;
            this.score = score;
            this.reason = reason;
        }
    }

    static List<Pick> rank(Mood mood, Interest interest, int minutes, Feedback feedback) {
        List<Pick> results = new ArrayList<>();
        for (Option option : Option.values()) {
            if (option.minutes > minutes) continue;
            History previous = feedback.lookup(mood, option);
            int experience = Math.round(4f * previous.total / (previous.attempts + 1));
            int score = (option.interest == interest ? 5 : 0) + (option.fit == mood ? 3 : 0)
                    + experience + (previous.attempts == 0 ? 1 : 0);
            String reason = previous.total > 0 ? "你在类似状态下尝试过，体验较好"
                    : option.interest == interest ? "符合你选的兴趣"
                    : option.fit == mood ? "适合你刚才选择的状态"
                    : previous.attempts == 0 ? "一个你还没试过的小活动" : "符合这次可用的时间";
            results.add(new Pick(option, score, reason));
        }
        results.sort(Comparator.comparingInt((Pick pick) -> pick.score).reversed());
        return results.subList(0, Math.min(2, results.size()));
    }
}
