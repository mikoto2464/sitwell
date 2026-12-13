package org.sitwell.companion;

import java.util.List;
import org.sitwell.companion.BreakSuggestions.History;
import org.sitwell.companion.BreakSuggestions.Interest;
import org.sitwell.companion.BreakSuggestions.Mood;
import org.sitwell.companion.BreakSuggestions.Option;
import org.sitwell.companion.BreakSuggestions.Pick;

final class BreakSuggestionsTest {
    private static final History NONE = new History(0, 0);

    private static void require(boolean condition, String message) {
        if (!condition) throw new AssertionError(message);
    }

    public static void main(String[] args) {
        List<Pick> shortBreak = BreakSuggestions.rank(Mood.OK, Interest.OBSERVE, 2, (m, o) -> NONE);
        require(shortBreak.size() == 2, "Offer two choices even with only two minutes available");
        for (Pick pick : shortBreak) require(pick.option.minutes <= 2, "Never offer a longer break than requested");
        require(BreakSuggestions.rank(Mood.OK, Interest.OBSERVE, 3, (m, o) -> NONE).get(0).option == Option.LIGHT,
                "Interest and time make the photography option available");

        require(BreakSuggestions.rank(Mood.TIRED, Interest.WALK, 3, (m, o) -> NONE).get(0).option == Option.STRETCH,
                "The first suggestion considers the current check-in");
        List<Pick> afterBadExperience = BreakSuggestions.rank(Mood.TIRED, Interest.WALK, 3,
                (m, o) -> m == Mood.TIRED && o == Option.STRETCH ? new History(1, -1) : NONE);
        require(afterBadExperience.get(0).option == Option.WALK, "Negative feedback changes the next recommendation");

        List<Pick> afterGoodExperience = BreakSuggestions.rank(Mood.RESTLESS, Interest.OBSERVE, 2,
                (m, o) -> m == Mood.RESTLESS && o == Option.MUSIC ? new History(1, 1) : NONE);
        require(afterGoodExperience.get(0).option == Option.MUSIC
                && afterGoodExperience.get(0).reason.contains("体验较好"), "Positive feedback raises rank and explains it");
        System.out.println("Break suggestions: time limits, interests, and feedback ranking passed");
    }
}
