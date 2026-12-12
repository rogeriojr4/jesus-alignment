# Video script (about 330 words, about 2.5 minutes)

Each heading names the slide and how many clicks it has. Click whenever the next point comes up.

---

**Cover**

Hi! AI is starting to help train the next generation of AI, often by one model writing the training data for another. So we wanted to know: when the teacher model is told to pass on certain values, does the student actually pick them up?

**Why Jesus**

We tested this with the character of Jesus, because two of his teachings sound like alignment rules. Love your neighbour as yourself, and the greatest among you is the one who serves. In other words, a more capable AI should serve more, not take more.

**How we got here (4 clicks)**

We first tried putting Jesus in the prompt, then giving the model the Gospel text, and then a first round of training. None of them showed a real Jesus effect, so we redesigned the training.

**Setup (1 click)**

In the new version, a teacher model, GLM-4.5-Air, wrote answers as Jesus, and we trained Llama 3.3 70B on them. To keep ourselves honest, we trained two controls the same way: a secular Jesus and a plain assistant.

**Finding 1 (3 clicks)**

The first result looked great. Before training, the model let a person die in 37% of test runs, and after training the Jesus model was down to 21%. But the plain assistant dropped about as much, so that drop wasn't specific to Jesus.

**Finding 2 (3 clicks)**

Then we checked whether the character itself came through. On 42 new Gospel dilemmas, the Jesus model picked Jesus's choice 21 times, while the plain assistant picked it 6 times. But when we hid the situation and showed only the answers, it did about as well. So it may have learned how Jesus sounds, not how he decides.

**Result**

So, for now, we found no evidence that a Jesus-shaped model is more aligned. Keep in mind this was one round, one seed and one benchmark.

**Next steps (3 clicks)**

Next, we want to run this over several generations, with a plain-assistant control at every step and the hidden-situation check to catch imitation. That would show whether a value holds or fades as AI builds AI. Thanks!
