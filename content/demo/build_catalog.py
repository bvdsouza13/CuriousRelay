"Rebuild original, unreviewed synthetic samples. This is server-only content, including answer keys."

import json
from pathlib import Path

BASE = Path(__file__).resolve().parent


def versioned(identifier):
    return dict(
        id=identifier,
        version_id=f"{identifier}-v1",
        version=1,
        origin="original_demo",
        review_status="pending_review",
        synthetic=True,
    )


# Each passage and its task material below was authored for this demonstration.
# Reading estimates and coaching instructions have NOT received professional review.
STORIES = [
    dict(
        slug="quiet-ball",
        title="The Quiet Ball",
        interest="soccer",
        pack="starter",
        text=(
            "Mina wanted to practise with her ball, but her little brother was resting. She "
            "looked at the small yard. A hard kick could send the ball against the fence with a"
            " bang. Mina asked her dad for a quieter idea. Together they set four cones in a "
            "square on the grass. Mina moved the ball with small taps, keeping it inside the "
            "square. When the ball reached a cone, she stopped and turned. Her dad watched from"
            " the steps. After a few turns, Mina noticed that slow taps helped her stay close "
            "to the ball. She had found a way to practise without making a big noise."
        ),
        recall=(
            "Where did Mina and her dad put the cones?",
            "On the grass",
            ["In the kitchen", "On the roof"],
        ),
        events=["Mina asked her dad for an idea.", "They set out four cones.", "Mina practised small taps."],
        focus="main_idea",
        prompt="What is this story mostly about?",
        answer="Mina finds a quiet way to practise with a ball.",
    ),
    dict(
        slug="shared-goal",
        title="A Goal for Everyone",
        interest="soccer",
        pack="starter",
        text=(
            "At the park, Eli and Jo made a goal with two bags. Their friend Sam wanted to join"
            " them. Sam had never played their passing game. Eli began to explain every rule at"
            " once. Sam looked puzzled. Jo asked everyone to pause. She showed one slow pass, "
            "then invited Sam to try it. Next, they practised taking turns. They moved the bags"
            " farther apart so there was more room to aim. Sam's first pass went beside the "
            "goal, but the next one went through. The friends kept playing. Eli decided that "
            "showing one step at a time had helped more than his long speech."
        ),
        recall=("What did the friends use to make a goal?", "Two bags", ["Two chairs", "Two trees"]),
        events=["Eli explained many rules.", "Jo showed one slow pass.", "Sam tried the passing game."],
        focus="inference",
        prompt="Why might Sam have looked puzzled at first? Use a clue from the story.",
        answer="Eli explained every rule at once, so Sam may have had too much to remember.",
    ),
    dict(
        slug="paper-bridge",
        title="The Paper Bridge",
        interest="building",
        pack="starter",
        text=(
            "Nia put a sheet of paper across two books to make a tiny bridge. She placed a toy "
            "car in the middle. The paper bent, and the car slid down. Nia did not throw the "
            "paper away. She folded it back and forth into a row of narrow ridges. Then she "
            "laid the folded paper across the same books. This time the bridge held the car. "
            "Nia drew both bridges in her notebook. Under the pictures, she wrote what she had "
            "changed. Her friend asked if two cars would fit. Nia smiled and reached for "
            "another car. That would be her next test."
        ),
        recall=("What did Nia put on the bridge?", "A toy car", ["A cup of water", "A large stone"]),
        events=["The flat paper bent.", "Nia folded narrow ridges.", "The folded bridge held the car."],
        focus="cause_effect",
        prompt="What change helped Nia's second bridge hold the car?",
        answer="She folded ridges into the paper instead of leaving it flat.",
    ),
    dict(
        slug="missing-wheel",
        title="The Missing Wheel",
        interest="building",
        pack="starter",
        text=(
            "Arun planned to build a small delivery cart from a box and four toy wheels. He "
            "found only three wheels in the parts tray. He checked under the table, but the "
            "fourth wheel was still missing. Arun could not finish his first plan. Instead, he "
            "drew a new cart with one wheel in front and two at the back. He asked an adult to "
            "help attach them safely. The new cart tipped when he put a heavy block near the "
            "front. Arun moved the block toward the middle. Now the cart rolled steadily across"
            " the floor. He saved his drawing beside the finished cart."
        ),
        recall=("How many wheels did Arun find?", "Three", ["One", "Five"]),
        events=[
            "Arun found only three wheels.",
            "He drew a new cart.",
            "He moved the block toward the middle.",
        ],
        focus="summarizing",
        prompt="Retell the problem, one change Arun made, and how the story ended.",
        answer=(
            "A wheel was missing, so Arun designed a three-wheel cart and moved the load until "
            "it rolled steadily."
        ),
    ),
    dict(
        slug="moon-notebook",
        title="The Moon Notebook",
        interest="space",
        pack="starter",
        text=(
            "On Monday evening, Tess saw a bright curved shape in the sky. Her aunt told her it"
            " was the Moon. Tess drew the shape in a notebook and wrote the date. A few "
            "evenings later, she looked again from the same window. The bright part looked "
            "wider. Tess drew another picture rather than erasing the first one. On Friday, "
            "clouds covered the sky. She wrote that she could not see the Moon that night. When"
            " she compared her pages, Tess could see what she had observed and what she had "
            "missed. She wanted to keep the notebook for a whole month."
        ),
        recall=(
            "Why could Tess not see the Moon on Friday?",
            "Clouds covered the sky",
            ["She lost her notebook", "Her window was painted"],
        ),
        events=["Tess drew a curved Moon.", "She drew a wider bright part.", "She recorded a cloudy night."],
        focus="main_idea",
        prompt="What is the main idea of Tess's notebook activity?",
        answer="Tess records observations over time, including nights when she cannot see the Moon.",
    ),
    dict(
        slug="space-packing",
        title="Packing for Planet Cedar",
        interest="space",
        pack="starter",
        text=(
            "Luca and Bea were writing a pretend space adventure. Their characters would visit "
            "an imaginary place called Planet Cedar. Luca filled a small paper bag with cards "
            "showing supplies. There were cards for food, water, a radio, and a huge sofa. The "
            "bag would not close. Bea reminded him that their pretend ship had limited room. "
            "They placed the cards in two groups: things the characters needed and things that "
            "were only nice to have. The sofa went into the second group. Now the bag closed. "
            "They added a note saying their story was make-believe, then began writing about "
            "the launch."
        ),
        recall=(
            "Which supply did the friends decide was only nice to have?",
            "A huge sofa",
            ["Water", "Food"],
        ),
        events=[
            "Luca filled the paper bag.",
            "They sorted the supply cards.",
            "They began writing about the launch.",
        ],
        focus="inference",
        prompt="Why did sorting the cards help the friends?",
        answer="Sorting helped them choose needed supplies that fit in the limited space.",
    ),
    dict(
        slug="beetle-path",
        title="A Path for a Beetle",
        interest="animals",
        pack="starter",
        text=(
            "Ivy spotted a beetle beside the garden path. A fallen leaf lay across its way. Ivy"
            " wanted a closer look, so she crouched at a distance and stayed still. The beetle "
            "climbed over the leaf, stopped, and then continued toward the soil. Ivy's cousin "
            "suggested picking it up. Ivy asked to watch without touching it instead. They "
            "noticed the beetle use its legs to cross a small twig. Soon it disappeared under "
            "another leaf. Ivy sketched the path in her notebook. She could describe what the "
            "beetle had done, but she could not tell exactly where it went after it "
            "disappeared."
        ),
        recall=("What did the beetle climb over first?", "A fallen leaf", ["A flowerpot", "A shoe"]),
        events=["Ivy spotted the beetle.", "The beetle crossed a twig.", "Ivy sketched its path."],
        focus="cause_effect",
        prompt="Why could Ivy not describe the beetle's whole journey?",
        answer="It disappeared under a leaf, where she could no longer see it.",
    ),
    dict(
        slug="cat-box",
        title="A Box for Pebble",
        interest="animals",
        pack="starter",
        text=(
            "The family cat, Pebble, hid under a chair when a loud truck passed the house. Rosa"
            " did not pull her out. She made a quiet corner with a blanket and an open "
            "cardboard box. Then Rosa sat nearby with a book. After a while, Pebble peeked out "
            "from under the chair. She walked slowly toward the box and sniffed its edge. Rosa "
            "kept reading quietly. Pebble stepped inside and curled up on the blanket. Later, "
            "Rosa told her brother what had happened. She said that Pebble had chosen the box "
            "herself. The family left the corner ready for another quiet rest."
        ),
        recall=(
            "What did Rosa put in the quiet corner?",
            "A blanket and an open box",
            ["A drum and a bell", "A bowl of paint"],
        ),
        events=["A loud truck passed.", "Rosa made a quiet corner.", "Pebble curled up in the box."],
        focus="summarizing",
        prompt="Retell how Rosa helped Pebble, including what Pebble chose to do.",
        answer=(
            "After a truck scared Pebble, Rosa made a quiet space and waited; Pebble chose to "
            "rest in the box."
        ),
    ),
    dict(
        slug="bench-plan",
        title="The Bench Plan",
        interest="friendship",
        pack="starter",
        text=(
            "Jun and Ada agreed to meet by a bench after lunch. Jun thought they meant the "
            "bench near the trees. Ada thought they meant the one beside the gate. Jun waited "
            "for a few minutes, then asked their teacher for help. The teacher helped the "
            "friends find each other. Ada pointed out that both places had benches. They "
            "decided to make a clearer plan next time. Ada drew a small map with the gate, "
            "trees, and the bench they would use. Jun added a star beside that bench. The next "
            "day they checked the map together before lunch and met in the same place."
        ),
        recall=("Who helped the friends find each other?", "Their teacher", ["A bus driver", "A shopkeeper"]),
        events=[
            "The friends waited at different benches.",
            "Their teacher helped them meet.",
            "They made a map.",
        ],
        focus="main_idea",
        prompt="What did Jun and Ada learn about making a plan?",
        answer="A plan is easier to follow when it names the meeting place clearly.",
    ),
    dict(
        slug="different-games",
        title="Two Ideas for Recess",
        interest="friendship",
        pack="starter",
        text=(
            "Malik wanted to draw a treasure map at recess. Wren wanted to play a running game."
            " Each friend hoped the other would choose the same activity. They sat together and"
            " explained their ideas. Malik liked inventing clues, while Wren liked moving "
            "around. Wren suggested drawing a short map first and then walking its route to "
            "find pretend treasure. Malik liked that plan, but asked for a rest stop along the "
            "way. They marked one beside a tree. Another friend joined them as the map reader. "
            "At the end of recess, they had tried parts of both ideas without needing everyone "
            "to enjoy exactly the same things."
        ),
        recall=("Where did the friends put a rest stop?", "Beside a tree", ["Inside a shop", "Behind a bus"]),
        events=[
            "The friends explained their ideas.",
            "They made a map with a rest stop.",
            "They followed the route.",
        ],
        focus="inference",
        prompt="Why might the final plan have worked for both friends?",
        answer="It included inventing clues and moving around, with a rest stop Malik requested.",
    ),
    dict(
        slug="ice-race",
        title="The Two Ice Cubes",
        interest="science",
        pack="starter",
        text=(
            "Leah put two similar ice cubes on separate plates. She placed one plate in a sunny"
            " spot and the other in the shade. Before starting, she guessed which cube would "
            "melt first. Every few minutes, she looked at both plates and drew what she saw. "
            "The cube in the sun became a puddle while part of the other cube remained. Leah "
            "wrote her result beside her guess. Her brother suggested trying again with much "
            "larger cubes. Leah said they should keep the cubes similar to each other for a "
            "fair comparison. They planned another test for the next sunny afternoon."
        ),
        recall=(
            "Which ice cube became a puddle first?",
            "The cube in the sun",
            ["The cube in the shade", "Neither cube melted"],
        ),
        events=["Leah placed the plates.", "She drew her observations.", "She wrote the result."],
        focus="cause_effect",
        prompt="Why did Leah want the next pair of cubes to be similar in size?",
        answer="Similar sizes would help make the comparison fair.",
    ),
    dict(
        slug="sound-cups",
        title="The Cup Message",
        interest="science",
        pack="starter",
        text=(
            "Omar and Nell made a pretend telephone with two paper cups and a string. An adult "
            "helped them attach the string. They stood close together, leaving it loose. Omar "
            "spoke softly into his cup, but Nell could not hear the message clearly. They moved"
            " farther apart until the string was straight. This time Nell heard Omar say, 'The "
            "red kite is ready.' They changed places so both could try listening. Next, they "
            "wrote down what they had changed and what they had noticed. They did not claim "
            "their cup telephone worked over every distance. They had tested only the space "
            "across their room."
        ),
        recall=(
            "What message did Nell hear clearly?",
            "The red kite is ready",
            ["The blue boat is lost", "The green bus is late"],
        ),
        events=[
            "They tried with loose string.",
            "They moved until the string was straight.",
            "They wrote down what they noticed.",
        ],
        focus="summarizing",
        prompt="Summarize the test, the change, and what the friends observed.",
        answer=(
            "The message was unclear with loose string; after straightening it they heard the "
            "message and recorded that result."
        ),
    ),
    dict(
        slug="club-ramp",
        title="The Club's Ramp",
        interest="building",
        pack="upper_elementary",
        text=(
            "The model-building club wanted a ramp that could carry a marble into a cardboard "
            "garage. Everyone proposed a steep slope because they expected more speed to help. "
            "During the first trial, the marble shot past the entrance. Suri suggested testing "
            "a gentler slope while keeping the starting point marked. The second trial reached "
            "the entrance but stopped at a rough edge. The team smoothed that edge and tried "
            "again. This time the marble entered the garage. They recorded each change "
            "separately. Their notes did not prove the ramp would work with every marble, but "
            "they showed which changes helped with the marble they had tested."
        ),
        recall=(
            "What stopped the marble during the second trial?",
            "A rough edge",
            ["A closed door", "A pile of sand"],
        ),
        events=[
            "A steep ramp sent the marble too far.",
            "A gentler ramp reached the entrance.",
            "The team smoothed the rough edge.",
        ],
        focus="cause_effect",
        prompt="Why was it useful to record each change separately?",
        answer="Separate notes let the club connect each change with what happened in that trial.",
    ),
    dict(
        slug="garden-rota",
        title="A Fair Garden Rota",
        interest="friendship",
        pack="upper_elementary",
        text=(
            "A class garden needed watering during a dry week. The first rota gave every "
            "student the same morning job. Noor noticed that some students arrived after the "
            "watering time because they took a later bus. The group discussed the problem "
            "without blaming those students. They listed other useful jobs: checking soil after"
            " lunch, recording plant growth, and cleaning tools. Each student chose a job that "
            "fit their schedule, and the group checked that all jobs were covered. The new plan"
            " was not identical for everyone. It gave everyone a way to contribute. At the end "
            "of the week, they reviewed which tasks still needed help."
        ),
        recall=(
            "Why could some students not do the morning job?",
            "They arrived on a later bus",
            ["The garden was indoors", "All tools were missing"],
        ),
        events=[
            "The first rota assigned one morning job.",
            "The group listed other jobs.",
            "Students chose tasks that fit their schedules.",
        ],
        focus="main_idea",
        prompt="What does the new rota show about sharing work fairly?",
        answer=("Different tasks can provide fair ways to contribute when people have different schedules."),
    ),
    dict(
        slug="night-light",
        title="A Better Night-Sky Plan",
        interest="space",
        pack="upper_elementary",
        text=(
            "The science club planned an evening of sky watching in the school courtyard. Their"
            " first visit was difficult because bright doorway lights shone toward the chairs. "
            "Some members suggested moving to a remote field. Others explained that families "
            "needed a nearby, accessible location. The club asked the caretaker about a safer "
            "corner of the courtyard. With adult permission, they moved their chairs away from "
            "the brightest lights while keeping paths lit. Clouds still hid several objects "
            "they hoped to see. Their report described the light problem they had reduced and "
            "the weather problem they could not control. They saved the plan for another "
            "evening."
        ),
        recall=(
            "Why did the club keep the event near school?",
            "Families needed a nearby accessible location",
            ["They wanted more doorway lights", "All remote fields were closed forever"],
        ),
        events=[
            "Bright lights made viewing difficult.",
            "The club discussed location needs.",
            "They moved chairs to a safer corner.",
        ],
        focus="inference",
        prompt="Why did the report mention both lighting and clouds?",
        answer="It separated a problem they reduced from a problem they could not control.",
    ),
    dict(
        slug="repair-cafe",
        title="The Repair Table",
        interest="building",
        pack="middle_school",
        text=(
            "At a neighborhood repair event, Casey helped record what visitors brought to the "
            "table. One person carried a lamp with a damaged cable. Another brought a jacket "
            "with a loose button. A volunteer explained that electrical repairs needed a "
            "qualified adult; Casey could help sort buttons and label items instead. The team "
            "used tags for waiting, being checked, repaired, and unable to repair. When a "
            "jacket was finished, its owner tested the new button before taking it home. Casey "
            "noticed that the tags prevented a partly checked item from being mistaken for a "
            "completed repair. Clear records mattered as much as a busy table."
        ),
        recall=(
            "Which item needed a qualified adult's electrical repair skills?",
            "The lamp with a damaged cable",
            ["The jacket button", "A paper label"],
        ),
        events=[
            "Visitors brought items to the table.",
            "The team added status tags.",
            "The jacket owner tested the repaired button.",
        ],
        focus="main_idea",
        prompt="Explain the main idea about clear records at the repair table.",
        answer="Status tags helped people distinguish unfinished checks from completed repairs.",
    ),
    dict(
        slug="team-survey",
        title="Whose Voices Were Missing?",
        interest="soccer",
        pack="middle_school",
        text=(
            "A student team surveyed classmates about a weekend soccer event. Most early "
            "replies favored Saturday morning. Before announcing the result, Devon checked how "
            "the survey had been shared. The link had appeared only in a group that met on "
            "Saturday mornings. Students with other activities might never have seen it. The "
            "team shared the same questions through the school bulletin and left time for more "
            "replies. The next set included more requests for Sunday afternoon. The team did "
            "not call either set of replies a perfect picture of the whole school. They "
            "reported how each group had been reached before choosing a time."
        ),
        recall=(
            "Where had the first survey link appeared?",
            "In a group that met on Saturday mornings",
            ["On every school desk", "In a public library book"],
        ),
        events=[
            "Early replies favored Saturday.",
            "Devon checked how the link was shared.",
            "The team shared the questions in the bulletin.",
        ],
        focus="inference",
        prompt="Why might the first set of replies have favored Saturday?",
        answer=(
            "The survey first reached people already available for a Saturday group, so other "
            "schedules may have been missed."
        ),
    ),
    dict(
        slug="stream-sample",
        title="One Sample, Careful Claims",
        interest="science",
        pack="middle_school",
        text=(
            "In a supervised outdoor science activity, Ren's group compared water clarity in "
            "two sealed sample jars provided by their teacher. One jar looked cloudier. A "
            "teammate wanted to write that the whole stream was polluted. Ren pointed out that "
            "they had only two samples and no test identifying what made them cloudy. The group"
            " described the difference they could observe and listed questions for further "
            "study. They also recorded where and when the teacher had collected the samples. "
            "Their report was less dramatic than the first suggestion, but it separated "
            "observation from explanation. The teacher invited them to plan what evidence "
            "another claim would need."
        ),
        recall=(
            "What difference could the group directly observe?",
            "One jar looked cloudier",
            ["Every stream animal was missing", "The exact chemical in the water"],
        ),
        events=[
            "The group compared two jars.",
            "Ren questioned the broad claim.",
            "They described observations and further questions.",
        ],
        focus="summarizing",
        prompt="Summarize how the group's final report differed from its first proposed claim.",
        answer=(
            "Instead of calling the whole stream polluted, the group reported observed "
            "cloudiness and questions requiring more evidence."
        ),
    ),
]

DRILLS = [
    (
        "close-gates",
        "Small-Touch Gates",
        ["close_control"],
        6,
        1,
        1,
        16,
        1,
        4,
        "A gentle solo route through two cone gates.",
        ("On level grass, place two gates two metres apart; each gate uses two cones one metre apart."),
        [
            "Check that the area is clear and choose a comfortable walking pace.",
            "Use small touches to guide the ball through the first gate.",
            "Stop the ball before reaching the second gate, then move through it.",
            "Walk back around the outside and repeat, resting whenever you want.",
        ],
        [
            "Keep the ball close enough to reach with your next touch.",
            "Look up when it is safe to check your route.",
        ],
    ),
    (
        "corner-colors",
        "Choose a Corner",
        ["close_control", "spatial_awareness"],
        7,
        1,
        1,
        25,
        1,
        4,
        "Choose an open corner before moving the ball toward it.",
        "Mark a five-by-five-metre square with four cones and give each corner a number.",
        [
            "Stand near the centre with the ball.",
            "Look at the corners and say a number.",
            "Move the ball slowly toward that corner and stop short of the cone.",
            "Look for a clear route back to the centre and repeat with another corner.",
        ],
        ["Choose your route before moving.", "Slow down as you approach the marker."],
    ),
    (
        "turn-return",
        "Turn and Return",
        ["turning"],
        6,
        1,
        1,
        20,
        1,
        2,
        "Practise changing direction at a marker without rushing.",
        "Place two cones four metres apart on a level, clear outdoor surface.",
        [
            "Start with the ball beside the first cone.",
            "Move toward the other cone at walking pace.",
            "Stop before the cone and use small touches to turn back safely.",
            "Return to the first cone and pause before repeating.",
        ],
        ["Leave room to turn without touching the cone.", "Keep the turn comfortable and controlled."],
    ),
    (
        "triangle-tour",
        "Triangle Tour",
        ["turning", "close_control"],
        8,
        1,
        1,
        30,
        2,
        3,
        "Follow a triangle and slow down before each change of direction.",
        "Place three cones in a triangle with sides about five metres long.",
        [
            "Check the route around all three cones.",
            "Guide the ball around the outside of the triangle.",
            "Pause before each corner and change direction with small touches.",
            "Rest, then try the route in the other direction.",
        ],
        ["Leave a safe gap around every cone.", "Accuracy matters more than speed."],
    ),
    (
        "partner-gate",
        "Partner Gate Pass",
        ["passing"],
        8,
        2,
        2,
        24,
        1,
        2,
        "Two people send a gentle ground pass through a wide gate.",
        ("Place two cones one metre apart; partners stand two metres from opposite sides of the gate."),
        [
            "Agree that either person may pause the practice.",
            "Send a gentle ground pass through the gate toward your partner.",
            "Your partner stops the ball before returning a gentle pass.",
            "Take turns, pausing to reset any ball that leaves the area.",
        ],
        ["Aim for the middle of the gate.", "Wait until your partner is ready."],
    ),
    (
        "solo-target",
        "Pass to a Space",
        ["passing"],
        6,
        1,
        1,
        25,
        1,
        2,
        "Aim a gentle pass between markers, then walk to collect it.",
        ("Make a one-metre-wide cone gate with clear stopping space behind it; begin three metres away."),
        [
            "Check that nobody is behind the gate.",
            "Aim a gentle ground pass toward the centre.",
            "Let the ball stop, then walk to collect it.",
            "Return to the same starting point and try again.",
        ],
        ["Use only enough force to reach the target.", "Reset safely before every pass."],
    ),
    (
        "receive-ready",
        "Receive and Reset",
        ["receiving"],
        8,
        2,
        2,
        24,
        1,
        2,
        "A partner sends gentle passes for controlled receiving.",
        "Place two cones four metres apart; one partner starts beside each cone.",
        [
            "Check that your partner is looking and ready.",
            "Send a gentle ground pass toward your partner.",
            "The receiver stops the ball nearby before sending it back.",
            "Pause after several turns and swap starting sides.",
        ],
        ["Prepare before the pass arrives.", "A comfortable first touch keeps the next action manageable."],
    ),
    (
        "receive-choose",
        "Receive, Look, Choose",
        ["receiving", "spatial_awareness"],
        10,
        2,
        2,
        36,
        2,
        4,
        "After receiving a pass, choose one of two clear return lanes.",
        ("Mark two wide gates with four cones; partners remain four metres apart with both lanes clear."),
        [
            "One partner sends a gentle ground pass.",
            "The receiver stops the ball and looks at both gates.",
            "Name a gate and send a gentle pass through it to the waiting partner.",
            "Pause and change roles, keeping all movement at a comfortable pace.",
        ],
        ["Look before choosing a lane.", "Keep the pass within your partner's comfortable reach."],
    ),
    (
        "ground-finish",
        "Ground Target Finish",
        ["shooting"],
        8,
        1,
        1,
        40,
        2,
        2,
        "Aim controlled ground shots toward a wide, empty target.",
        ("Use two cones as a two-metre target with a clear safe run-out behind; start four metres away."),
        [
            "An adult checks that nobody can enter behind the target.",
            "Place the ball at the starting point.",
            "Send a controlled low shot toward the target without using maximum power.",
            "Wait for the ball to stop, collect it, and reset.",
        ],
        ["Aim before kicking.", "Control and a clear area matter more than force."],
    ),
    (
        "shield-shadow",
        "Shielding Without Contact",
        ["shielding"],
        8,
        2,
        2,
        25,
        2,
        4,
        "Explore keeping your body between a stationary ball and a distant partner.",
        ("Mark a five-by-five-metre square; partners agree on a no-contact rule and a one-metre gap."),
        [
            "Stand near a stationary ball while your partner stays at least one metre away.",
            "Your partner walks slowly to one side without trying to take the ball.",
            "Turn comfortably so you remain between the ball and your partner.",
            "Stop and reset, then swap roles; do not push or hold.",
        ],
        ["Keep space between people.", "Move slowly and stop if either person is uncomfortable."],
    ),
    (
        "mirror-space",
        "Defending Mirror Steps",
        ["defending"],
        7,
        2,
        2,
        25,
        1,
        4,
        "Practise watching a partner and maintaining safe space, without tackling.",
        (
            "Mark a five-by-five-metre square; two partners face each other with a two-metre "
            "gap. No ball is needed."
        ),
        [
            "Agree on a slow walking pace and no contact.",
            "The leader takes a few steps sideways within the square.",
            "The other partner follows the direction while keeping the gap.",
            "Pause, switch roles and repeat. Stop at the boundary rather than chasing.",
        ],
        ["Watch the partner and the boundary.", "Keep movements small enough to stop safely."],
    ),
    (
        "scan-space",
        "Look for Open Space",
        ["spatial_awareness"],
        7,
        1,
        1,
        36,
        1,
        4,
        "Choose a clear route before moving to an empty corner.",
        "Mark a six-by-six-metre square with four cones and place the ball near the centre.",
        [
            "Pause and look around the whole square.",
            "Choose a corner with a clear route and name it.",
            "Guide the ball toward that corner at walking pace.",
            "Stop, look again and choose the next route; do not rush.",
        ],
        ["Looking is a separate step before moving.", "Stop if someone enters your route."],
    ),
]


def build():
    passages, questions, drills, visuals = [], [], [], []
    for index, story in enumerate(STORIES):
        identifier = f"passage-{story['slug']}"
        text = story["text"]
        question_ids = [f"{identifier}-q{i}" for i in range(1, 4)]
        age_min = {"starter": 6, "upper_elementary": 9, "middle_school": 11}[story["pack"]]
        passage = versioned(identifier) | dict(
            title=story["title"],
            text=text,
            word_count=len(text.split()),
            estimated_level="Author-estimated second-grade-style"
            if story["pack"] == "starter"
            else "Author-estimated upper-elementary text; review pending",
            accessibility_estimate=(
                "Short connected sentences; vocabulary and difficulty are author estimates, not "
                "validated levels."
            ),
            age_min=age_min,
            age_max=14,
            challenge=1 if story["pack"] == "starter" else 2,
            interests=[story["interest"]],
            pack=story["pack"],
            question_ids=question_ids,
            visual_ids=[],
        )
        passages.append(passage)
        prompt, correct, distractors = story["recall"]
        options = [correct, *distractors] if index % 2 == 0 else [distractors[0], correct, distractors[1]]
        quote = correct.lower()
        start = text.lower().find(quote)
        evidence = [[start, start + len(correct)]] if start >= 0 else [[0, len(text)]]
        common = dict(passage_id=identifier, passage_version_id=f"{identifier}-v1", permitted_visual_ids=[])
        questions.append(
            versioned(question_ids[0])
            | common
            | dict(
                skill="recall",
                prompt=prompt,
                type="choice",
                options=options,
                acceptable_answers=[correct],
                rubric="The selected answer must match the stated event or detail in the passage.",
                evidence_locations=evidence,
                hints=[
                    "Find the sentence that mentions the detail in the question.",
                    f"The passage says: {correct}.",
                ],
            )
        )
        ordered = story["events"]
        questions.append(
            versioned(question_ids[1])
            | common
            | dict(
                skill="sequencing",
                prompt="Put these events in the order they happened.",
                type="sequence",
                options=[ordered[2], ordered[0], ordered[1]],
                acceptable_answers=[ordered],
                rubric="All three events appear exactly once in the order given by the passage.",
                evidence_locations=[[0, len(text)]],
                hints=[
                    "Look for what happened before the characters made a change.",
                    f"The first event is: {ordered[0]}",
                ],
            )
        )
        questions.append(
            versioned(question_ids[2])
            | common
            | dict(
                skill=story["focus"],
                prompt=story["prompt"],
                type="free_text",
                options=[],
                acceptable_answers=[story["answer"]],
                rubric=(
                    f"Accept a supported paraphrase, not only the example wording: {story['answer']} "
                    "Ask for clarification when the response is ambiguous. Do not penalize spelling or "
                    "a different valid phrasing."
                ),
                evidence_locations=[[0, len(text)]],
                hints=[
                    "Think about the problem, the change, and what happened afterward.",
                    "Point to a sentence that supports your explanation; more than one wording can work.",
                ],
            )
        )
    for row in DRILLS:
        slug, title, skills, duration, low, high, area, difficulty, cones, description, setup, steps, cues = (
            row
        )
        equipment = ["cones"] if slug == "mirror-space" else ["ball", "cones"]
        counts = {"cones": cones} | ({} if slug == "mirror-space" else {"ball": 1})
        drills.append(
            versioned(f"drill-{slug}")
            | dict(
                title=title,
                description=description,
                skills=skills,
                duration_minutes=duration,
                min_participants=low,
                max_participants=high,
                required_equipment=equipment,
                equipment_counts=counts,
                space_m2=area,
                allowed_locations=["outdoor"],
                age_min=6,
                age_max=14,
                difficulty=difficulty,
                setup=setup,
                steps=steps,
                coaching_cues=cues,
                safety_notes=[
                    (
                        "Original sample: caregiver or educator review is required before real-child "
                        "publication."
                    ),
                    "Use a clear, level area; wear suitable footwear; pause for rest or discomfort.",
                    "No heading, tackles, pushing or physical contact in this sample.",
                ],
                source_ids=[f"source-{slug}-v1"],
                visual_ids=[],
            )
        )
    diagram_positions = [
        (
            0,
            [(160, 80), (240, 80), (160, 220), (240, 220)],
            [(200, 260)],
            (200, 245),
            [(200, 235, 200, 90, "1. Through the gates")],
        ),
        (
            2,
            [(200, 70), (200, 230)],
            [(160, 230)],
            (180, 225),
            [(185, 220, 185, 90, "1. Go"), (215, 90, 215, 220, "2. Return")],
        ),
        (
            4,
            [(160, 150), (240, 150)],
            [(200, 50), (200, 250)],
            (200, 70),
            [(200, 80, 200, 230, "1. Gentle ground pass")],
        ),
        (
            6,
            [(100, 150), (300, 150)],
            [(110, 160), (290, 160)],
            (130, 160),
            [(140, 160, 270, 160, "1. Pass; 2. stop")],
        ),
    ]
    for index, cones, players, ball, arrows in diagram_positions:
        drill = drills[index]
        visual_id = f"visual-{drill['id']}"
        drill["visual_ids"].append(visual_id)
        elements = [dict(kind="cone", x=x, y=y, label=f"Cone {i + 1}") for i, (x, y) in enumerate(cones)]
        elements += [
            dict(kind="player", x=x, y=y, label=f"Player {i + 1}") for i, (x, y) in enumerate(players)
        ]
        elements += [dict(kind="ball", x=ball[0], y=ball[1], label="Ball")]
        elements += [
            dict(kind="arrow", x=x, y=y, x2=x2, y2=y2, label=label) for x, y, x2, y2, label in arrows
        ]
        visuals.append(
            versioned(visual_id)
            | dict(
                domain="soccer",
                activity_id=drill["id"],
                activity_version_id=drill["version_id"],
                width=400,
                height=300,
                question_ids=[],
                answer_revealing=False,
                elements=elements,
                alt_text=(
                    f"Setup for {drill['title']}: {len(players)} player(s), "
                    f"{len(cones)} cones and one ball. {drill['setup']} "
                    "Arrows show the route, not precise body mechanics."
                ),
            )
        )
    for index in [0, 2, 8, 10]:
        passage = passages[index]
        visual_id = f"visual-{passage['id']}-sequence"
        passage["visual_ids"].append(visual_id)
        elements = []
        for order, event in enumerate(STORIES[index]["events"]):
            y = 20 + order * 110
            elements.append(dict(kind="box", x=20, y=y, x2=580, y2=y + 70, label=f"{order + 1}. {event}"))
            if order < 2:
                elements.append(dict(kind="arrow", x=300, y=y + 72, x2=300, y2=y + 105, label="Then"))
        visuals.append(
            versioned(visual_id)
            | dict(
                domain="reading",
                activity_id=passage["id"],
                activity_version_id=passage["version_id"],
                question_ids=[passage["question_ids"][1]],
                width=600,
                height=340,
                answer_revealing=True,
                alt_text="Sequence organizer: " + " Then, ".join(STORIES[index]["events"]),
                elements=elements,
            )
        )
    slots = []
    for domain, skills in [
        ("soccer", ["close_control", "passing", "receiving"]),
        ("reading", ["sequencing", "inference", "summarizing"]),
    ]:
        for skill in skills:
            slots.append(
                versioned(f"video-slot-{domain}-{skill}")
                | dict(
                    domain=domain,
                    title=f"{skill.replace('_', ' ').title()} video awaiting review",
                    intended_skill=skill,
                    provider=None,
                    url=None,
                    segment_start_ms=None,
                    segment_end_ms=None,
                    availability="unavailable",
                    transcript_status="unavailable",
                    note=(
                        "Catalog slot only. Identity, rights, availability, content, segment timing and "
                        "accessibility alternatives are unverified. No video has been approved."
                    ),
                )
            )
    catalog = dict(
        catalog_version="original-demo-1",
        label="Synthetic demonstration — original samples awaiting human review",
        interests=["soccer", "building", "space", "animals", "friendship", "science"],
        equipment=["ball", "cones"],
        learner=dict(
            id="demo-learner-river",
            display_name="River",
            synthetic=True,
            age_range="8–10",
            interests=["space", "building"],
            soccer_profile=dict(id="demo-soccer-profile-river", target_skills=["close_control"]),
            reading_profile=dict(
                id="demo-reading-profile-river",
                target_skills=["sequencing"],
                accessibility="starter",
                synthetic=True,
            ),
        ),
        drills=drills,
        passages=passages,
        questions=questions,
        visuals=visuals,
        video_slots=slots,
    )
    (BASE / "catalog.json").write_text(json.dumps(catalog, indent=2, ensure_ascii=False) + "\n")
    manifests = []
    for item, domain in [(d, "soccer") for d in drills] + [(p, "reading") for p in passages]:
        manifests.append(
            dict(
                source_id=(item["source_ids"][0] if domain == "soccer" else f"source-{item['id']}-v1"),
                title=item["title"],
                domain=domain,
                location=f"catalog.json#{item['id']}",
                publisher="Curious Relay original demonstration",
                usage_status="original_demo",
                version=item["version_id"],
                owner="synthetic_demo",
                visibility="demo_private",
                review_status="pending_review",
                external_indexing_enabled=False,
            )
        )
    (BASE / "manifests.json").write_text(json.dumps(manifests, indent=2) + "\n")
    return catalog


if __name__ == "__main__":
    data = build()
    print(
        f"Wrote {len(data['drills'])} drills, {len(data['passages'])} passages, "
        f"{len(data['questions'])} questions."
    )
    print("Starter word counts:", [p["word_count"] for p in data["passages"] if p["pack"] == "starter"])
