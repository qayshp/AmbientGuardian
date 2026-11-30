# Public test photographs

Each upstream image was resized with area interpolation to fit inside 512 × 512 and encoded as JPEG at quality 85. The upright fixture also uses an explicit crop. No EXIF metadata was copied. The benchmark reads the committed bytes unchanged.

| File | Scene and credit | Source and reuse |
| --- | --- | --- |
| walk.jpg | One person walking along the White House colonnade. Pete Souza, December 12, 2012, P121212PS-1122. | [Source and public domain notice](https://commons.wikimedia.org/wiki/File:Barack_Obama_walks_along_the_Colonnade.jpg) |
| walk2.jpg | Second colonnade walk, Lawrence Jackson, February 14, 2011. | [Source and public domain notice](https://commons.wikimedia.org/wiki/File:President_Barack_Obama_walks_along_the_Colonnade_of_the_White_House,_Feb._14,_2011.jpg) |
| upright.jpg | Crop of the walk2 original showing the person at larger scale. Crop rectangle x=470, y=1850, width=1140, height=850 from the 4056 × 2704 photograph, then resize to 507 × 378. | [Lawrence Jackson original and public domain notice](https://commons.wikimedia.org/wiki/File:President_Barack_Obama_walks_along_the_Colonnade_of_the_White_House,_Feb._14,_2011.jpg) |
| camera.jpg | Photographer behind a camera. Lav Varshney, CC0. | [scikit-image catalog](https://scikit-image.org/docs/stable/api/skimage.data.html#skimage.data.camera) and [original PNG](https://github.com/scikit-image/scikit-image/blob/v0.25.2/skimage/data/camera.png) |
| chelsea.jpg | Chelsea the cat, Stefan van der Walt, CC0. | [scikit-image catalog](https://scikit-image.org/docs/stable/api/skimage.data.html#skimage.data.chelsea) and [original PNG](https://github.com/scikit-image/scikit-image/blob/v0.25.2/skimage/data/chelsea.png) |
| astronaut.jpg | Partially visible person in an orange suit, NASA portrait of Eileen Collins, public domain. | [scikit-image catalog and license](https://scikit-image.org/docs/stable/api/skimage.data.html#skimage.data.astronaut) and [original PNG](https://github.com/scikit-image/scikit-image/blob/v0.25.2/skimage/data/astronaut.png) |
| aldrin.jpg | Full-body lunar spacesuit, Neil Armstrong/NASA, AS11-40-5903. | [NASA catalog](https://images.nasa.gov/details/as11-40-5903), [public domain attribution](https://commons.wikimedia.org/wiki/File:AS11-40-5903_-_Buzz_Aldrin_by_Neil_Armstrong_(full_frame).jpg) and [download](https://images-assets.nasa.gov/image/as11-40-5903/as11-40-5903~medium.jpg) |

walk.jpg (SHA-256 70dc19732b88c90dda4622f21bc3bc910229215786c5b1665d3e3897d06139f0) is the fixed cross-device workload. HOG returned a positive on this image, but localization placed its only box on the background. The close crop upright.jpg is the separate, verified positive used by the diagnostic window. Both examples were deliberately selected after inspecting outputs. These photos cannot estimate accuracy or establish that a real camera is fresh.
