<script>
  import { base } from '$app/paths';
</script>

<svelte:head>
  <title>Madrid Affiliated Projects</title>
  <meta name="robots" content="noindex" />
</svelte:head>

<main class="affiliates-page">
  <section class="affiliates-section" aria-label="Madrid affiliated projects">
    <a href={base + '/timeline'}>Back to Dataset Timelines</a>
    <p class="intro-text">
      Our data for the Teatro de la Cruz and the Teatro del Príncipe are derived from the print work
      <cite>Cartelera teatral madrileña del siglo XVIII: 1708-1808</cite>, eds. René Andioc and Mireille Coulon
      (Toulouse: Presses universitaires du Mirail, 1996). We thank Professor Coulon for permission to use the data
      that she and Professor Andioc compiled. Beatriz Valero de Urquía has created the digital version of the data that we present here.
    </p>
    <figure class="theater-figure">
      <img src={base + '/images/principe-theater.jpg'} width="1200" height="926" alt="Painting of a masked ball inside the Teatro del Príncipe">
      <figcaption>
        Luis Paret y Alcázar, <cite>Baile en máscara, Teatro del Príncipe</cite>
        [Masked Ball at the Prince's Theater], ca. 1761. Image courtesy of Wikimedia Commons.
      </figcaption>
    </figure>
  </section>
</main>

<style>
  .affiliates-page {
    background: #F6F3DE;
    min-height: 100vh;
  }

  .affiliates-section {
    max-width: 1000px;
    margin: 4rem auto;
    padding: 0 2rem;
  }

  .intro-text {
    margin: 1.5rem 0 2rem;
    color: #333;
    font-size: 1.05rem;
    line-height: 1.7;
  }

  .theater-figure {
    max-width: 580px;
    margin: 0 auto;
  }

  .theater-figure img {
    display: block;
    width: 100%;
    height: auto;
  }

  .theater-figure figcaption {
    margin-top: 0.75rem;
    color: #333;
    font-size: 0.9rem;
    line-height: 1.5;
    text-align: center;
  }
</style>
